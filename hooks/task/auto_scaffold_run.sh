#!/usr/bin/env bash
# Scaffolds a /task run's task graph, with the run in the machine's `start` state, the
# moment a /task is requested, if this session has no run yet -- instead of relying on
# the model to remember to run new_taskgraph.py. Registered on two events, because a
# /task can arrive by either path:
#   PreToolUse on the Skill tool  -- the model calls the top-level `task` skill.
#   UserPromptSubmit              -- the user types `/task ...` (or `/amanuensis:task ...`);
#                                    the harness can expand that straight into the prompt
#                                    with no Skill tool call, so the first path never sees it.
# Whichever fires first scaffolds; the other finds the run and leaves it alone.
# Getting this wrong is silent, not loud: a run that never gets scaffolded never trips
# any of the other task/ hooks either -- active_run.sh finds nothing, so
# allowed_actions_guard.sh, state_transition_guard.sh, and stamp_approval.sh all pass
# every tool call through unrestricted, with no task graph ever recording the run.
set -euo pipefail

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"

input=$(cat)
session_id=$(jq -r '.session_id // empty' <<<"$input")
cwd=$(jq -r '.cwd // empty' <<<"$input")

[ -n "$session_id" ] || { echo '{}'; exit 0; }

prompt=$(jq -r '.prompt // empty' <<<"$input")
if [ -n "$prompt" ]; then
  # UserPromptSubmit: only a prompt that starts with the task command.
  re='^[[:space:]]*/(amanuensis:)?task([[:space:]]+(.*))?$'
  [[ "$prompt" =~ $re ]] || { echo '{}'; exit 0; }
  title="${BASH_REMATCH[3]:-}"
else
  # PreToolUse: only the top-level `task` skill itself, not a machine skill it invokes.
  skill=$(jq -r '.tool_input.skill // empty' <<<"$input")
  case "$skill" in
    task|*:task) ;;
    *) echo '{}'; exit 0 ;;
  esac
  title=$(jq -r '.tool_input.args // empty' <<<"$input")
fi
[ -n "$title" ] || title="/task (no description given)"

# A run this session already scaffolded (the other event got here first, a reopened
# /task mid-run) is left alone -- new_taskgraph.py is a one-shot per run. active_run.sh
# sets task_graph_file empty when there is none, which is exactly the question here.
source "$plugin_root/hooks/task/active_run.sh"
if [ -n "$task_graph_file" ]; then
  echo '{}'
  exit 0
fi

if [ -n "$cwd" ] && [ -d "$cwd" ]; then
  repo_root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null || echo "$cwd")
else
  repo_root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
fi
project_name=$(basename "$repo_root")
graphs_dir="$lectern_root/$project_name/tasks/graphs"

python3 "$plugin_root/skills/task/taskgraph/new_taskgraph.py" "$graphs_dir" \
  --session-id "$session_id" --title "$title" --repo "$repo_root" >&2

echo '{}'
