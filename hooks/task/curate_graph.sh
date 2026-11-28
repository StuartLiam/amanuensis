#!/usr/bin/env bash
# PostToolUse hook on Bash for /task runs: after each move of the run's state, starts the
# graph curation chain in the background so the run's graph records what the run learned.
#
# Nothing here decides what to record, and no state does. The hook only says WHEN: a move
# just ended a state, so that state's work is now in the transcript. The chain
# (lib/curate_chain.sh) reads the transcript since the last drain and lets the agents
# decide -- graph-info-parser splits it, graph-curator judges what is worth keeping,
# graph-keeper writes it. Raw input is the transcript, not tool events: the conclusions
# and the user's answers are in the messages, and tool results are in it too.
#
# The hook never calls a model and returns in milliseconds. Only the detached chain costs.
# Two things keep it safe to fire on every move:
#
#   Concurrency. One flock per session, held by the chain for its whole life. A move that
#   lands while a chain runs just returns; the chain re-drains before it exits, so nothing
#   is left behind. graph.py's own lock makes the keeper's writes safe against the main agent.
#
#   Recursion. The chain's Bash calls fire this hook again. AMANUENSIS_KEEPER is set on the
#   chain and checked first, so a chain never starts a chain.
set -euo pipefail

if [ -n "${AMANUENSIS_KEEPER:-}" ]; then echo '{}'; exit 0; fi

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"
input=$(cat)
[ "$(jq -r '.tool_name // empty' <<<"$input")" = "Bash" ] || { echo '{}'; exit 0; }

# Only a move: a transition.py call that is not --show.
command=$(jq -r '.tool_input.command // empty' <<<"$input")
[[ "$command" =~ fsm/transition\.py ]] && [[ "$command" != *--show* ]] || { echo '{}'; exit 0; }

session_id=$(jq -r '.session_id // empty' <<<"$input")
transcript=$(jq -r '.transcript_path // empty' <<<"$input")
[ -n "$session_id" ] || { echo '{}'; exit 0; }

# The move that ends a run lands the run in `end` or `abandoned@...`. Its drain must still find it.
include_finished=1
# shellcheck source=/dev/null
source "$plugin_root/hooks/task/active_run.sh"
[ -n "$task_graph_file" ] && [ -n "$task_id" ] || { echo '{}'; exit 0; }
# shellcheck source=/dev/null
source "$plugin_root/hooks/task/lib/run_state.sh"
[ "$machine_version" = "3" ] || { echo '{}'; exit 0; }

# A move of a live run that cannot start the chain leaves a marker in its graph.
skip() {
  python3 "$plugin_root/hooks/task/lib/mark_curation.py" "$task_graph_file" "$task_id" "$1" || true
  echo '{}'; exit 0
}
command -v claude >/dev/null 2>&1 || skip no_claude
[ -f "$transcript" ] || skip no_transcript

# Beside the run's graph, under scriptorium's Lectern: live run data lives there, not in assets/.
# The run log (logs/<slug>.log) is the run's durable record, the way graphs/<slug>.json is its
# graph. The chain's working files (locks, cursors, slices, its own log) stay in keeper/.
tasks_dir="$(cd "$(dirname "$task_graph_file")/.." && pwd)"
keeper_dir="$tasks_dir/keeper"
slug="$(basename "$task_graph_file" .json)"
mkdir -p "$keeper_dir" "$tasks_dir/logs"

# A run's last move drains whatever is left, however small.
min_chars=400
case "$command" in *" end"|*" end "*|*" end@"*|*" abandoned@"*) min_chars=1 ;; esac

exec 9>"$keeper_dir/$session_id.lock"
flock -n 9 || { echo '{}'; exit 0; }

PLUGIN_ROOT="$plugin_root" GRAPH="$task_graph_file" TASK_ID="$task_id" REPO="$repo_root" \
  TRANSCRIPT="$transcript" KEEPER_DIR="$keeper_dir" KEY="$session_id" MIN_CHARS="$min_chars" \
  RUN_LOG="$tasks_dir/logs/$slug.log" DONE="$keeper_dir/$slug.done" \
  SCRIPTORIUM_ROOT="$scriptorium_root" \
  setsid nohup "$plugin_root/hooks/task/lib/curate_chain.sh" \
  >>"$keeper_dir/$session_id.log" 2>&1 </dev/null &
disown || true

echo '{}'
