#!/usr/bin/env bash
# Sourced after active_run.sh. Sets current_state and machine_version (empty when the
# task node has none) from ONE jq read of the task graph, so a hook stays on the hot path.
# Empty when no run. Hooks act only on machine_version=3 and pass anything else through.
# Requires $task_graph_file and $task_id.
current_state=""
machine_version=""
if [ -n "${task_graph_file:-}" ] && [ -n "${task_id:-}" ]; then
  _line=$(jq -rs --arg id "$task_id" \
    '[.[] | select(.kind == "node" and .id == $id)][0].attrs | "\(.current_state // "")|\(.machine_version // "")"' \
    "$task_graph_file" 2>/dev/null || echo "|")
  current_state="${_line%%|*}"
  machine_version="${_line##*|}"
fi
