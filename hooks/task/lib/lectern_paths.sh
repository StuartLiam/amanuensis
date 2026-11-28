#!/usr/bin/env bash
# Sourced, not executed. Shared by every hook that needs to resolve a
# scriptorium-backed path: a /task run's live currGraph<NNN>.json (which can
# live under scriptorium's Lectern/<repo>/tasks/, one subtree per repo, not one
# shared directory) and each project's overarching knowledge graph (scriptorium's
# Persistent/knowledge_graphs/<project>.json, a single always-open file) and the
# knowledge_graphs CRUD code itself (scriptorium's lib/knowledge_graphs/,
# moved out of this plugin since it's a generic library, not
# amanuensis-specific). Requires $plugin_root already set by the caller.
#
# ponytail: hardcoded personal path, same corner Bridge's own TaskIndex.cs
# already cuts for the same data. Upgrade path: read from a config file if
# this ever runs on more than one machine.
scriptorium_root="${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}"
lectern_root="$scriptorium_root/Lectern"
persistent_root="$scriptorium_root/Persistent"
persistent_kg_dir="$persistent_root/knowledge_graphs"
lib_root="$scriptorium_root/lib"
kg_code_dir="$lib_root/knowledge_graphs"

# Every currGraph*.json this session could possibly own: every repo's own Lectern
# graphs folder. land moves a run's file out of here the moment it archives,
# so anything still matched by this glob belongs to an unfinished run by
# definition -- no separate "in_progress" flag needed to tell a live run from
# a finished one.
lectern_graph_globs() {
  shopt -s nullglob
  local files=("$lectern_root"/*/tasks/graphs/currGraph*.json)
  shopt -u nullglob
  # printf with zero arguments still runs its format string once, emitting a
  # blank line that mapfile would read back as one spurious empty element --
  # only print when there is actually something to print.
  ((${#files[@]})) && printf '%s\n' "${files[@]}"
  return 0
}
