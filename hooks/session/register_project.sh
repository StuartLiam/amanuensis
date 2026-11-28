#!/usr/bin/env bash
# SessionStart hook: on every session in a project that has amanuensis loaded,
# ensure resources/<project-name>/ exists for that project, bootstrap that
# project's overarching knowledge graph file (scriptorium's Persistent tier)
# so M-knowlage-graph reads never hit a missing file, and surface this
# session's session_id so /task (skills/task/SKILL.md) can record it on the
# task node when it scaffolds a run's task graph (new_taskgraph.py) --
# that's what hooks/task/active_run.sh later matches on.
set -euo pipefail

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"
source "$plugin_root/hooks/task/lib/lectern_paths.sh"

input=$(cat)
session_id=$(jq -r '.session_id // empty' <<<"$input")

project_root=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
project_name=$(basename "$project_root")

# ponytail: two different project roots sharing a basename collide into one
# resources/ folder (and knowledge graph file); disambiguate with a path
# hash if that starts happening.
mkdir -p "$CLAUDE_PLUGIN_ROOT/resources/$project_name"

mkdir -p "$persistent_kg_dir"
touch "$persistent_kg_dir/$project_name.json"

jq -n --arg sid "$session_id" '{
  hookSpecificOutput: {
    hookEventName: "SessionStart",
    additionalContext: "amanuensis session_id: \($sid)"
  }
}'
