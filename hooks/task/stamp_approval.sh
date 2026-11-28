#!/usr/bin/env bash
# PostToolUse hook on AskUserQuestion for /task runs: records each question and the label
# the user chose as an `answer` node on the run's task graph, stamped with the state and
# move it was asked in (skills/task/fsm/record_answer.py). A state with a `human` attr in
# the machine file is left only after an answer recorded during that visit -- see
# skills/task/fsm/runtime.py. Only this hook records answers; knowledge_graph_guard.sh
# denies a model Bash call that names record_answer.py.
#
# Answer shapes are read defensively: an object {question: label} under .tool_response.answers,
# or the text form `"question"="label"`. Anything unrecognised records nothing (fail closed:
# the human state stays shut).
set -euo pipefail

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"

input=$(cat)
session_id=$(jq -r '.session_id // empty' <<<"$input")
[ -n "$session_id" ] || { echo '{}'; exit 0; }

source "$plugin_root/hooks/task/active_run.sh"
[ -n "$task_graph_file" ] && [ -n "$task_id" ] || { echo '{}'; exit 0; }
source "$plugin_root/hooks/task/lib/run_state.sh"
[ "$machine_version" = "3" ] || { echo '{}'; exit 0; }

# Pairs of "question<TAB>label", from whichever shape the payload uses.
pairs=$(jq -r '
  (.tool_response.answers // empty) | if type == "object" then to_entries[] | "\(.key)\t\(.value)" else empty end
' <<<"$input" 2>/dev/null || true)
if [ -z "$pairs" ]; then
  pairs=$(jq -r '(.tool_response | strings) // (.tool_response.content // empty | strings) // empty' <<<"$input" 2>/dev/null \
    | grep -oE '"[^"]+"="[^"]*"' | sed -E 's/^"(.*)"="(.*)"$/\1\t\2/' || true)
fi
[ -n "$pairs" ] || { echo '{}'; exit 0; }

while IFS=$'\t' read -r question label; do
  [ -n "$question" ] || continue
  python3 "$plugin_root/skills/task/fsm/record_answer.py" "$task_graph_file" "$question" "$label" >/dev/null 2>&1 \
    || echo "stamp_approval: could not record an answer to '$question'" >&2
done <<<"$pairs"

echo '{}'
