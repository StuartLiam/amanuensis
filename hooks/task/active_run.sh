#!/usr/bin/env bash
# Sourced, not executed. Resolves which /task run owns the current session and
# sets task_graph_file / repo_root / task_id (empty if none), by reading the
# task node's session_id/repo attrs straight off each candidate currGraph<NNN>.json
# -- there is no separate currSteps file to source them from any more. Shares
# its path resolution with the other task hooks via lib/lectern_paths.sh, rather
# than each keeping its own inline copy.
# Requires: $plugin_root and $session_id already set by the caller.

source "$plugin_root/hooks/task/lib/lectern_paths.sh"

task_graph_file=""
repo_root=""
task_id=""

mapfile -t _graph_files < <(lectern_graph_globs)

# Nothing archives a run's graph when it ends yet, so a currGraph*.json under a Lectern dir
# may belong to a finished run. A run whose current_state is `end`, `abandoned` or
# `abandoned@<branch>` is finished and is skipped, so a new /task in the same session gets
# its own run. A caller that must still see the run it just finished sets
# include_finished=1 before sourcing this (curate_graph.sh: the last move's drain).
# If more than one live run matches this session, prefer the most recently written file.
_best_mtime=-1
for _f in "${_graph_files[@]}"; do
  _task=$(jq -s '[.[] | select(.kind == "node" and .type == "task")][0] // empty' "$_f")
  [ -n "$_task" ] || continue
  _file_session_id=$(jq -r '.attrs.session_id // empty' <<<"$_task")
  [ "$_file_session_id" = "$session_id" ] || continue
  case "$(jq -r '.attrs.current_state // empty' <<<"$_task")" in
    end | abandoned | abandoned@*) [ -n "${include_finished:-}" ] || continue ;;
  esac
  _mtime=$(stat -c '%Y' "$_f" 2>/dev/null || stat -f '%m' "$_f" 2>/dev/null || echo 0)
  if [ "$_mtime" -gt "$_best_mtime" ]; then
    _best_mtime="$_mtime"
    task_graph_file="$_f"
    repo_root=$(jq -r '.attrs.repo // empty' <<<"$_task")
    task_id=$(jq -r '.id // empty' <<<"$_task")
  fi
done

[ -n "$repo_root" ] || { task_graph_file=""; task_id=""; }
