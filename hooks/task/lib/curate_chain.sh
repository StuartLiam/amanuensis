#!/usr/bin/env bash
# Runs the graph curation chain for one /task run, detached, from hooks/task/curate_graph.sh.
# Not a hook itself. Three headless `claude -p` stages, one per agent file, in order:
#
#   graph-info-parser  transcript slice -> atomic typed chunks   (PARSED)
#   graph-curator      chunks -> the ones worth keeping (KEPT), plus cited evidence (CURATED)
#   graph-keeper       KEPT + CURATED -> nodes and edges in the run's graph
#
# Each stage's prompt is its agent file's body, its model and tools come from that file's
# frontmatter, and the values it needs are appended the way the agent's Calling section says.
# The stages pass files, not text, so a stage that fails leaves its input on disk beside the log.
#
# Needs in the environment: PLUGIN_ROOT GRAPH TASK_ID REPO TRANSCRIPT KEEPER_DIR KEY MIN_CHARS
# RUN_LOG DONE SCRIPTORIUM_ROOT. A headless agent may only touch its working directory, so each
# stage is granted scriptorium (its slice files, the graph scripts, Archive and Shelves).
# The caller holds the run's flock on fd 9 and this process inherits it, so one chain runs per
# session at a time. A round that leaves more log behind starts another round.
#
# Two cursors. drain_transcript.py appends the transcript to RUN_LOG (the run's durable log)
# and moves the transcript cursor at once, because the log now holds it. slice_log.py cuts
# RUN_LOG from the DONE offset. DONE moves only when the graph has taken the slice: after
# graph-keeper succeeds, or after a round that had nothing to write. A stage that fails leaves
# DONE where it was, so the next chain cuts the same slice again.
set -uo pipefail

export AMANUENSIS_KEEPER=1
dir="$KEEPER_DIR"; lib="$PLUGIN_ROOT/hooks/task/lib"
slice="$dir/$KEY.slice"; parsed="$dir/$KEY.parsed"; kept="$dir/$KEY.kept"; curated="$dir/$KEY.curated"
log="$dir/$KEY.log"

# stage <agent> <values...>: run one agent headless with its own prompt, model and tools.
stage() {
  local file="$PLUGIN_ROOT/agents/$1.md"; shift
  local model tools
  model=$(sed -n '2,/^---$/{s/^model:[[:space:]]*//p}' "$file" | head -1)
  tools=$(sed -n '2,/^---$/{s/^tools:[[:space:]]*//p}' "$file" | head -1 | sed 's/Bash/Bash(python3:*)/; s/,/ /g')
  local prompt
  prompt="$(sed '1{/^---$/!q};1,/^---$/d' "$file")

$(printf '%s\n' "$@")"
  set -f
  # shellcheck disable=SC2086
  claude -p "$prompt" --model "${model:-sonnet}" --allowed-tools $tools \
    --add-dir "$SCRIPTORIUM_ROOT" --permission-mode acceptEdits --no-session-persistence >>"$log" 2>&1
  local rc=$?
  set +f
  return $rc
}

# fail <stage>: the graph did not take the slice. DONE stays put, and the run's graph gets a
# curation_failure node so the run can see it.
fail() {
  echo "chain: $1 failed" >>"$log"
  python3 "$lib/mark_curation.py" "$GRAPH" "$TASK_ID" "$1" "$(cat "$DONE" 2>/dev/null || echo 0)" >>"$log" 2>&1
  exit 1
}

# commit: the graph has taken the slice, so DONE moves to where the slice ended.
commit() { mv -f "$DONE.pending" "$DONE"; }

# next_slice: log what the transcript added, then cut the log from DONE.
next_slice() {
  python3 "$lib/drain_transcript.py" "$TRANSCRIPT" "$dir/$KEY.cursor" "$RUN_LOG" || fail drain
  python3 "$lib/slice_log.py" "$RUN_LOG" "$DONE" "$slice" "$MIN_CHARS"
}

while next_slice; do
  rm -f "$parsed" "$kept" "$curated"
  common=("GRAPH=$GRAPH" "TASK_ID=$TASK_ID")
  stage graph-info-parser "${common[@]}" "RAW=$slice" "OUT=$parsed" || fail parser
  [ -s "$parsed" ] || { rm -f "$slice"; commit; continue; }
  stage graph-curator "${common[@]}" "PARSED=$parsed" "SOURCES=$REPO/resources" "OUT=$curated" "KEPT=$kept" || fail curator
  keeper_in=("${common[@]}" "REPO=$REPO")
  [ -s "$kept" ] && keeper_in+=("PARSED=$kept")
  [ -s "$curated" ] && keeper_in+=("CURATED=$curated")
  if [ ${#keeper_in[@]} -gt 3 ]; then
    stage graph-keeper "${keeper_in[@]}" || fail keeper
  fi
  commit
  rm -f "$slice" "$parsed" "$kept" "$curated"
  MIN_CHARS=400
done
