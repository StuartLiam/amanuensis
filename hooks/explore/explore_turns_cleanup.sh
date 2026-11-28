#!/usr/bin/env bash
# SubagentStop gate: deletes the per-agent counter file explore_turn_limit.sh
# left under assets/explore_turns/, so it doesn't linger after the agent it
# was tracking is gone.
set -euo pipefail

input=$(cat)
agent_type=$(jq -r '.agent_type // empty' <<<"$input")

if [ "$agent_type" != "Explore" ]; then
  echo '{}'
  exit 0
fi

agent_id=$(jq -r '.agent_id // empty' <<<"$input")
if [ -n "$agent_id" ]; then
  rm -f "$CLAUDE_PLUGIN_ROOT/assets/explore_turns/$agent_id"
fi

echo '{}'
