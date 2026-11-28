#!/usr/bin/env bash
# PreToolUse gate on Edit/Write: every folder/subfolder under resources/ must carry an
# INDEX.md with a "## <FolderName>" header and one "### <EntryName>" heading per file or
# subfolder it directly contains (each with a quick description in the body below it).
# Rationale: see NORTH_STAR.md at the plugin root.
set -euo pipefail

resources_root="$CLAUDE_PLUGIN_ROOT/resources"

input=$(cat)
tool_name=$(jq -r '.tool_name // empty' <<<"$input")
file_path=$(jq -r '.tool_input.file_path // empty' <<<"$input")

if [ -z "$file_path" ]; then
  echo '{}'
  exit 0
fi

case "$file_path" in
  "$resources_root"/*) ;;
  *)
    echo '{}'
    exit 0
    ;;
esac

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

resulting_content() {
  case "$tool_name" in
    Write)
      jq -r '.tool_input.content // ""' <<<"$input"
      ;;
    Edit)
      local old new replace_all current count
      old=$(jq -r '.tool_input.old_string // ""' <<<"$input")
      new=$(jq -r '.tool_input.new_string // ""' <<<"$input")
      replace_all=$(jq -r '.tool_input.replace_all // false' <<<"$input")
      current=""
      [ -f "$file_path" ] && current=$(cat "$file_path")
      count=1
      [ "$replace_all" = "true" ] && count=0
      python3 -c '
import sys
current, old, new, count = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sys.stdout.write(current.replace(old, new) if count == 0 else current.replace(old, new, count))
' "$current" "$old" "$new" "$count"
      ;;
    *)
      [ -f "$file_path" ] && cat "$file_path" || printf ''
      ;;
  esac
}

dir_path=$(dirname "$file_path")
folder_name=$(basename "$dir_path")
base_name=$(basename "$file_path")
index_file="$dir_path/INDEX.md"

if [ "$base_name" = "INDEX.md" ]; then
  content=$(resulting_content)

  grep -qF "## $folder_name" <<<"$content" ||
    deny "INDEX.md in '$dir_path' must have a '## $folder_name' header naming its folder."

  missing=""
  while IFS= read -r -d '' entry; do
    entry_name=$(basename "$entry")
    [ "$entry_name" = "INDEX.md" ] && continue
    grep -qF "### $entry_name" <<<"$content" || missing="$missing $entry_name"
  done < <(find "$dir_path" -mindepth 1 -maxdepth 1 -print0 2>/dev/null)

  [ -z "$missing" ] ||
    deny "INDEX.md in '$dir_path' is missing a '### <name>' entry (with a quick description) for:$missing"

  echo '{}'
  exit 0
fi

# Any other file or subfolder under resources/ needs a matching entry already in the
# folder's INDEX.md — add the entry (and the folder's INDEX.md itself if missing) first.
[ -f "$index_file" ] ||
  deny "'$dir_path' has no INDEX.md yet. Create $index_file first with a '## $folder_name' header and a '### $base_name' entry (quick description) before writing this."

grep -qF "### $base_name" "$index_file" ||
  deny "'$index_file' is missing a '### $base_name' entry. Add it (with a quick description) before writing this file."

echo '{}'
