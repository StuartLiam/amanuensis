#!/usr/bin/env bash
# PreToolUse gate on Edit/Write: keeps resources/**/*.md short enough to stay a fast,
# grep/glob-friendly lookup cache rather than growing into a document store.
# Rationale: see NORTH_STAR.md at the plugin root.
set -euo pipefail

# ponytail: line-count is a proxy for "fits in one grep/read", not a measured grep
# benchmark. Bump this if a legitimate resource note needs more room.
MAX_LINES=200

input=$(cat)
tool_name=$(jq -r '.tool_name // empty' <<<"$input")
file_path=$(jq -r '.tool_input.file_path // empty' <<<"$input")

if [ -z "$file_path" ]; then
  echo '{}'
  exit 0
fi

case "$file_path" in
  "$CLAUDE_PLUGIN_ROOT"/resources/*.md) ;;
  *)
    echo '{}'
    exit 0
    ;;
esac

case "$tool_name" in
  Write)
    content=$(jq -r '.tool_input.content // ""' <<<"$input")
    line_count=$(printf '%s' "$content" | wc -l)
    ;;
  Edit)
    old_string=$(jq -r '.tool_input.old_string // ""' <<<"$input")
    new_string=$(jq -r '.tool_input.new_string // ""' <<<"$input")
    replace_all=$(jq -r '.tool_input.replace_all // false' <<<"$input")
    current=""
    [ -f "$file_path" ] && current=$(cat "$file_path")
    count=1
    [ "$replace_all" = "true" ] && count=0
    result=$(python3 -c '
import sys
current, old, new, count = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sys.stdout.write(current.replace(old, new) if count == 0 else current.replace(old, new, count))
' "$current" "$old_string" "$new_string" "$count")
    line_count=$(printf '%s' "$result" | wc -l)
    ;;
  *)
    echo '{}'
    exit 0
    ;;
esac

if [ "$line_count" -le "$MAX_LINES" ]; then
  echo '{}'
  exit 0
fi

reason="resources/**/*.md is a fast grep/glob lookup cache, capped at $MAX_LINES lines to stay quick to scan. '$file_path' would be $line_count lines. Split it into multiple smaller notes instead."

jq -n --arg reason "$reason" '{
  hookSpecificOutput: {
    hookEventName: "PreToolUse",
    permissionDecision: "deny",
    permissionDecisionReason: $reason
  }
}'
