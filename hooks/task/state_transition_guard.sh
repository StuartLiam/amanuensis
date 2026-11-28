#!/usr/bin/env bash
# PreToolUse gate on Bash: denies any command that sets a task node's current_state attr
# (a knowledge_graphs/update.py --attr current_state=... call, direct or via any other script) unless
# it's skills/task/fsm/transition.py itself -- the one script that checks the machine
# before advancing. Same shape as knowledge_graph_guard.sh forcing store writes
# through a specific script. `IS_ENABLED` toggle below for maintenance.
set -euo pipefail

IS_ENABLED=true
[ "$IS_ENABLED" = "true" ] || { echo '{}'; exit 0; }

input=$(cat)
tool_name=$(jq -r '.tool_name // empty' <<<"$input")
[ "$tool_name" = "Bash" ] || { echo '{}'; exit 0; }

command=$(jq -r '.tool_input.command // empty' <<<"$input")

# Only a command that IS a transition.py call may mention current_state=. Merely containing
# the name (`update.py ... current_state=x; echo transition.py`) is not enough, and neither
# is chaining anything onto a real call.
is_transition='^[[:space:]]*(python3?|/usr/bin/python3?)[[:space:]]+[^[:space:]]*fsm/transition\.py[[:space:]]'
shell_meta='[;&|`$<>]'

case "$command" in
  *current_state=*)
    if [[ "$command" =~ $is_transition ]] && ! [[ "$command" =~ $shell_meta ]] && [[ "$command" != *$'\n'* ]]; then
      echo '{}'; exit 0
    fi
    jq -n --arg reason \
      "'$command' sets current_state directly. Route it through skills/task/fsm/transition.py <graph> <task_id> <to_state> instead -- it checks the machine before advancing. Set IS_ENABLED=false in hooks/task/state_transition_guard.sh to disable this gate for maintenance." \
      '{
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: $reason
        }
      }'
    exit 0
    ;;
  *)
    echo '{}'
    exit 0
    ;;
esac
