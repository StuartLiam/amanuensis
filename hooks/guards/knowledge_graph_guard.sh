#!/usr/bin/env bash
# PreToolUse gate: denies direct Read/Edit/Write of scriptorium's
# Persistent/knowledge_graphs/*.json or this plugin's assets/tasks/graphs/*.json
# (plus scriptorium's Lectern/*/tasks/graphs/*.json), and any Bash command that
# references any of those paths without going through one of
# knowledge_graphs/{create,read,update,delete}.py or task's own
# transition.py/lookup.py/atelier.py/new_taskgraph.py scripts. Same shape as index_query_guard.sh, for
# the two graph stores that hook doesn't cover -- see skills/task/SKILL.md's "Knowledge
# graph" section. Both stores are graph.py's JSON-Lines format (one node/edge per line);
# a raw Write of an ordinary JSON document breaks every future Graph.load() of it.
# create.py/update.py on a run graph (Lectern/*/tasks/graphs, assets/tasks/graphs) is further
# limited to the curation chain: it needs AMANUENSIS_KEEPER in the environment.
set -euo pipefail

IS_ENABLED=true   # set to false here to disable this gate for maintenance

if [ "$IS_ENABLED" != "true" ]; then
  echo '{}'
  exit 0
fi

plugin_root="${CLAUDE_PLUGIN_ROOT%/}"
task_graphs_dir="$plugin_root/assets/tasks/graphs"
source "$plugin_root/hooks/task/lib/lectern_paths.sh"
kg_dir="$persistent_kg_dir"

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
      "$kg_dir"/*.json | "$task_graphs_dir"/*.json | "$lectern_root"/*/tasks/graphs/*.json)
        deny "'$file_path' is a knowledge_graphs-managed JSON-Lines store. Read/write it through knowledge_graphs/create.py, read.py, update.py, or delete.py (or skills/task/fsm/transition.py, clients/lookup.py, clients/atelier.py) instead of $tool_name-ing it directly. Set IS_ENABLED=false in hooks/guards/knowledge_graph_guard.sh to disable this gate for maintenance."
        ;;
      *)
        echo '{}'
        ;;
    esac
    ;;
  Bash)
    command=$(jq -r '.tool_input.command // empty' <<<"$input")
    # record_answer.py writes a human's answer. Only hooks call it (stamp_approval.sh) -- a
    # hook is not intercepted here. A model naming it in a command would be answering for the user.
    if [[ "$command" == *"record_answer.py"* ]]; then
      deny "'record_answer.py' records a human's answer and is run only by hooks. Ask the user with AskUserQuestion -- a hook records the answer."
    fi
    lectern_graph_ref=false
    [[ "$command" == *"$lectern_root"* && "$command" == *"/tasks/graphs"* ]] && lectern_graph_ref=true
    # A run's graph is written only by the curation chain (lib/curate_chain.sh exports
    # AMANUENSIS_KEEPER, and its headless agents inherit it). The main agent and any subagent
    # it starts have no such variable, so create.py/update.py on a run graph is denied there.
    # The persistent knowledge graph is not a run graph and stays open to them.
    if { [ "$lectern_graph_ref" = true ] || [[ "$command" == *"$task_graphs_dir"* || "$command" == *"assets/tasks/graphs"* ]]; } \
       && { [[ "$command" == *"create.py"* ]] || [[ "$command" == *"update.py"* ]]; } \
       && [ -z "${AMANUENSIS_KEEPER:-}" ]; then
      deny "'$command' writes a /task run's graph with create.py/update.py. Only the curation chain (graph-info-parser, graph-curator, graph-keeper, started by hooks/task/curate_graph.sh) writes it. Read it with read.py, or move the run with skills/task/fsm/transition.py."
    fi
    if { [[ "$command" == *"$kg_dir"* \
       || "$command" == *"$task_graphs_dir"* || "$command" == *"assets/tasks/graphs"* ]] \
       || [ "$lectern_graph_ref" = true ]; } \
       && [[ "$command" != *"create.py"* ]] \
       && [[ "$command" != *"read.py"* ]] \
       && [[ "$command" != *"update.py"* ]] \
       && [[ "$command" != *"delete.py"* ]] \
       && [[ "$command" != *"transition.py"* ]] \
       && [[ "$command" != *"lookup.py"* ]] \
       && [[ "$command" != *"atelier.py"* ]] \
       && [[ "$command" != *"new_taskgraph.py"* ]] \
       && [[ "$command" != mv\ * ]] \
       && [[ "$command" != mkdir\ * ]]; then
      deny "'$command' references a knowledge_graphs-managed store directly. Route it through create.py/read.py/update.py/delete.py (cwd knowledge_graphs/), or skills/task/fsm/transition.py (and clients/lookup.py, clients/atelier.py). Set IS_ENABLED=false in hooks/guards/knowledge_graph_guard.sh to disable this gate for maintenance."
    fi
    echo '{}'
    ;;
  *)
    echo '{}'
    ;;
esac
