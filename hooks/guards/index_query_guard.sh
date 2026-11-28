#!/usr/bin/env bash
# PreToolUse gate: denies direct Read/Edit/Write of assets/repo_index/*.json, and any
# Bash command that references that path without going through index/query.py (reads)
# or index/index_repo.py (the only sanctioned writer). Forces all index lookups through
# the query script instead of ad-hoc cat/jq/Read on the generated JSON.
set -euo pipefail

IS_ENABLED=true   # set to false here to disable this gate for maintenance

if [ "$IS_ENABLED" != "true" ]; then
  echo '{}'
  exit 0
fi

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"
index_dir="$plugin_root/assets/repo_index"

input=$(cat)
tool_name=$(jq -r '.tool_name // empty' <<<"$input")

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

case "$tool_name" in
  Read|Edit|Write)
    file_path=$(jq -r '.tool_input.file_path // empty' <<<"$input")
    case "$file_path" in
      "$index_dir"/*.json)
        deny "'$file_path' is a repo-index file. Query it through index/query.py instead of $tool_name-ing it directly. Set IS_ENABLED=false in hooks/guards/index_query_guard.sh to disable this gate for maintenance."
        ;;
      *)
        echo '{}'
        ;;
    esac
    ;;
  Bash)
    command=$(jq -r '.tool_input.command // empty' <<<"$input")
    if [[ "$command" == *"$index_dir"* || "$command" == *"assets/repo_index"* ]] \
       && [[ "$command" != *"index_repo.py"* ]] \
       && [[ "$command" != *"query.py"* ]]; then
      deny "'$command' references assets/repo_index/ directly. Route index reads through 'python3 query.py ...' (or writes through index_repo.py). Set IS_ENABLED=false in hooks/guards/index_query_guard.sh to disable this gate for maintenance."
    fi
    echo '{}'
    ;;
  *)
    echo '{}'
    ;;
esac
