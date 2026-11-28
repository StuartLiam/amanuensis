#!/usr/bin/env bash
# PreToolUse gate: caps Explore subagents at 10 tool-call turns each, so a
# read-only search agent can't sprawl into unbounded exploration.
set -euo pipefail

input=$(cat)
agent_type=$(jq -r '.agent_type // empty' <<<"$input")

if [ "$agent_type" != "Explore" ]; then
  echo '{}'
  exit 0
fi

agent_id=$(jq -r '.agent_id // empty' <<<"$input")
if [ -z "$agent_id" ]; then
  echo '{}'
  exit 0
fi

counters_dir="$CLAUDE_PLUGIN_ROOT/assets/explore_turns"
mkdir -p "$counters_dir"
counter_file="$counters_dir/$agent_id"

turns=0
[ -f "$counter_file" ] && turns=$(<"$counter_file")

if [ "$turns" -ge 10 ]; then
  jq -n '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: "Explore subagent turn limit (10) reached. Stop exploring and report findings now."
    }
  }'
  exit 0
fi

echo "$((turns + 1))" > "$counter_file"
echo '{}'
