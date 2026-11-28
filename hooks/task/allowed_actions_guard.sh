#!/usr/bin/env bash
# PreToolUse gate on every tool: while a /task run is active for this session, denies any
# tool call not in the current state's allowed_actions list, per
# skills/task/fsm/v3/state_machine_v3.jsonl. current_state is a node id of that file.
# A state with no allowed_actions (start/end) or no active run at all passes everything
# through unchanged. In a state that lacks Edit and Write, a Bash command that looks like a
# file write is denied too (lib/bash_writes.py).
# `IS_ENABLED` toggle below for maintenance.
set -euo pipefail

IS_ENABLED=true
[ "$IS_ENABLED" = "true" ] || { echo '{}'; exit 0; }

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"
state_machine="$plugin_root/skills/task/fsm/v3/state_machine_v3.jsonl"

input=$(cat)
tool_name=$(jq -r '.tool_name // empty' <<<"$input" 2>/dev/null || true)
session_id=$(jq -r '.session_id // empty' <<<"$input" 2>/dev/null || true)

if [ -z "$tool_name" ] || [ -z "$session_id" ]; then
  echo '{}'
  exit 0
fi

source "$plugin_root/hooks/task/active_run.sh"

if [ -z "$task_graph_file" ] || [ -z "$task_id" ]; then
  echo '{}'
  exit 0
fi

# One jq read gives the state and the machine version.
source "$plugin_root/hooks/task/lib/run_state.sh"

if [ -z "$current_state" ] || [ "$machine_version" != "3" ]; then
  echo '{}'
  exit 0
fi

allowed=$(jq -s --arg s "$current_state" \
  '[.[] | select(.kind == "node" and .id == $s)][0].attrs.allowed_actions // []' \
  "$state_machine")

# An empty allowed_actions list (start/end) means "not a working state" -- nothing to gate.
[ "$(jq 'length' <<<"$allowed")" -gt 0 ] || { echo '{}'; exit 0; }

deny() {
  jq -n --arg reason "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: $reason
    }
  }'
  exit 0
}

if jq -e --arg t "$tool_name" 'index($t) != null' <<<"$allowed" >/dev/null; then
  # A state without Edit and Write may not change files, and Bash is not a way around that.
  # lib/bash_writes.py reads the command text (a heuristic, see its header for the ceiling).
  if [ "$tool_name" = "Bash" ] && ! jq -e 'index("Edit") != null or index("Write") != null' <<<"$allowed" >/dev/null; then
    why=$(jq -r '.tool_input.command // empty' <<<"$input" | python3 "$plugin_root/hooks/task/lib/bash_writes.py" || true)
    [ -z "$why" ] || deny "Bash may not change files in state '$current_state' ($why). Only a state with Edit and Write may. If this state genuinely needs to, that's a machine-file edit, not a one-off bypass."
  fi
  echo '{}'
  exit 0
fi

jq -n --arg reason \
  "'$tool_name' is not in state '$current_state''s allowed_actions ($(jq -c . <<<"$allowed")) -- see skills/task/fsm/v3/$(basename "$state_machine"). If this state genuinely needs it, that's a machine-file edit, not a one-off bypass." \
  '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: $reason
    }
  }'
