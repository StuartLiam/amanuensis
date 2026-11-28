#!/usr/bin/env bash
# PreToolUse gate on the Read tool: denies a whole-file read (neither offset nor
# limit set) of a text file longer than MAX_LINES. Windowed reads, small files,
# and binary/empty files pass. Forces Grep to locate what's needed, then a
# windowed Read for just that region -- including when the goal is to edit a big
# file (read the slice you're changing, not the whole thing).
set -euo pipefail

IS_ENABLED=true   # set to false here to disable this gate for maintenance

if [ "$IS_ENABLED" != "true" ]; then
  echo '{}'
  exit 0
fi

MAX_LINES=250

input=$(cat)
file=$(jq -r '.tool_input.file_path // empty' <<<"$input")
offset=$(jq -r '.tool_input.offset // empty' <<<"$input")
limit=$(jq -r '.tool_input.limit // empty' <<<"$input")

# windowed read, or nothing to check -> allow
if [ -n "$offset" ] || [ -n "$limit" ] || [ -z "$file" ] || [ ! -f "$file" ]; then
  echo '{}'
  exit 0
fi

# binary or empty -> not our business (images, PDFs, notebooks)
if ! grep -Iq . "$file" 2>/dev/null; then
  echo '{}'
  exit 0
fi

lines=$(wc -l < "$file" 2>/dev/null || echo 0)

if [ "$lines" -gt "$MAX_LINES" ]; then
  jq -n --arg f "$file" --arg n "$lines" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: ("Whole-file Read blocked: " + $f + " is " + $n + " lines (limit " + "250" + "). Grep for what you need, then Read with offset/limit for that region. Editing the file is not an exception - read the slice you are changing. Small files (<=250 lines) still read whole.")
    }
  }'
  exit 0
fi

echo '{}'
