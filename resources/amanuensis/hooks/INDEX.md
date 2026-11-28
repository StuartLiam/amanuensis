## hooks

Organized into subfolders by concern: `guards/` (generic tool-use safety gates), `resources/` (the `resources/` INDEX.md convention), `explore/` (Explore subagent turn cap), `session/` (SessionStart bootstrap), `task/` (the `/task` skill's own hooks).

### explore/explore_turn_limit.sh
PreToolUse gate: caps each Explore subagent at 10 tool-call turns, tracked per agent_id under assets/explore_turns/, so a read-only search agent can't sprawl into unbounded exploration.

### explore/explore_turns_cleanup.sh
SubagentStop gate: deletes the assets/explore_turns/<agent_id> counter file explore_turn_limit.sh created for that Explore subagent, so the directory doesn't accumulate stale files.

### guards/full_read_guard.sh
PreToolUse gate on Read: denies a whole-file read (neither offset nor limit set) of a text file over 250 lines; windowed reads, small files, and binary/empty files pass. `MAX_LINES` toggle at the top. Forces Grep + windowed Read, including before an edit.

### guards/git_readonly_guard.sh
PreToolUse gate on Bash: denies any git subcommand not on a read-only allowlist (status/diff/log/show/etc).

### guards/index_query_guard.sh
PreToolUse gate: denies direct Read/Edit/Write of assets/repo_index/*.json, and any Bash command referencing that path outside index/query.py (reads) or index/index_repo.py (the sanctioned writer). `IS_ENABLED` toggle at the top for maintenance.

### guards/knowledge_graph_guard.sh
PreToolUse gate: denies direct Read/Edit/Write of scriptorium's Persistent/knowledge_graphs/*.json, this plugin's legacy assets/tasks/graphs/*.json, or scriptorium's Lectern/*/tasks/graphs/*.json (all three are graph.py's JSON-Lines format), and any Bash command referencing any of those paths outside knowledge_graphs/{create,read,update,delete}.py or task's own transition.py/lookup.py/atelier.py/new_taskgraph.py (mv/mkdir exempted), and any Bash command naming record_answer.py (only the AskUserQuestion hook runs it). create.py/update.py on a run graph (Lectern/*/tasks/graphs or the legacy assets path) is further denied unless `AMANUENSIS_KEEPER` is set, which only the curation chain sets, so only its agents write a run graph. Same shape as index_query_guard.sh, for the graph stores it doesn't cover. `IS_ENABLED` toggle at the top for maintenance.

### hooks.json
Registers all hook scripts under this folder's subfolders against their PreToolUse/PostToolUse/SessionStart/Stop/SubagentStop events.

### resources/resources_index_guard.sh
PreToolUse gate on Edit/Write under resources/: requires each folder's INDEX.md to have a "## FolderName" header and a "### entry" heading for every file/subfolder it contains.

### resources/resources_structure_guard.sh
PreToolUse gate on Edit/Write under resources/: denies writing/editing any .md file there past a 200-line cap, to keep it grep-fast.

### session/register_project.sh
SessionStart hook: creates resources/<project-basename>/ and bootstraps scriptorium's Persistent/knowledge_graphs/<project-basename>.json (empty file if not already present) for whatever project loaded the plugin this session.

### task/active_run.sh
NOT REGISTERED — sourced, never executed as a hook itself. Resolves which /task run owns the current session and sets task_graph_file/repo_root/task_id by reading the task node's session_id/repo attrs straight off each candidate currGraph<NNN>.json, delegating the path resolution to lib/lectern_paths.sh. Skips a finished run (current_state `end`, `abandoned` or `abandoned@...`) so a new /task in the same session gets its own run, unless the caller set `include_finished=1` first. Sourced by task/allowed_actions_guard.sh, task/stamp_approval.sh, task/curate_graph.sh and task/auto_scaffold_run.sh (all registered).

### task/auto_scaffold_run.sh
Registered twice: PreToolUse on the Skill tool (the model calls the top-level `task` skill) and UserPromptSubmit (the user types `/task ...` or `/amanuensis:task ...`, which can expand into the prompt with no Skill call). Whichever fires first, when this session has no active /task run yet it scaffolds one (new_taskgraph.py), with the run in the machine's `start` state. The other finds the run via active_run.sh and leaves it alone. Uses the hook payload's `cwd` to find the repo.

### task/allowed_actions_guard.sh
PreToolUse gate on every tool: while a /task run is active for this session, denies any tool call not in the current state's `allowed_actions` list, per skills/task/fsm/v3/state_machine_v3.jsonl (current_state is a machine node id; e.g. Edit/Write only in the states that make changes). In a state that lists neither Edit nor Write, a Bash command that looks like a file write is denied too (lib/bash_writes.py), so Bash is not a way around the list. A state with no allowed_actions (start, end), a run whose task node lacks `machine_version=3`, a finished run, or no active run passes everything through. `IS_ENABLED` toggle at the top for maintenance.

### task/state_transition_guard.sh
PreToolUse gate on Bash: denies any command that sets a task node's current_state attr directly (a raw knowledge_graphs/update.py call) unless it's skills/task/fsm/transition.py itself -- the only script that checks the machine before advancing. `IS_ENABLED` toggle at the top for maintenance.

### task/curate_graph.sh
DISABLED (not registered in hooks.json, removed to save tokens: each move started three headless model sessions). Re-add a PostToolUse `Bash` entry pointing at this script to turn it back on. PostToolUse hook on Bash for /task runs. Fires on a `transition.py` call that is not `--show`, i.e. each time a run leaves a state, and starts the graph curation chain detached (lib/curate_chain.sh) so the run's graph records what the run learned. It decides nothing about what to record. It only says when. Passes over a run that is not machine_version 3 and over a call made by a chain itself (`AMANUENSIS_KEEPER`, checked first). One flock per session under the run's `Lectern/<project>/tasks/keeper/` means one chain at a time. A move that lands during a chain returns, and the chain re-drains before it exits. A move into `end` or `abandoned@...` drains the tail however small, and finds the run it just finished (`include_finished=1`). The run's durable log is `Lectern/<project>/tasks/logs/<slug>.log`, its curation cursor `keeper/<slug>.done`. When a move cannot start the chain (no `claude`, no transcript) it leaves a `curation_failure` marker in the run's graph (lib/mark_curation.py). Returns in milliseconds and never calls a model.

### task/stamp_approval.sh
PostToolUse hook on AskUserQuestion for /task runs: records each question and the label the user chose as an `answer` node on the run's task graph (skills/task/fsm/record_answer.py), stamped with the state and move it was asked in. A state with a `human` attr in the machine file is left only after such an answer. Only this hook records answers; knowledge_graph_guard.sh denies a model Bash call naming record_answer.py.

### task/lib/run_state.sh
NOT REGISTERED -- sourced after active_run.sh. Sets `current_state` and `machine_version` (empty when absent) from one jq read of the task node, so allowed_actions_guard.sh keeps its single-read hot path. Hooks act only on machine_version=3.

### task/lib/curate_chain.sh
NOT REGISTERED -- run detached by task/curate_graph.sh. Loops: append the transcript to the run log (lib/drain_transcript.py), cut the log from the done cursor (lib/slice_log.py), then three headless `claude -p` stages, each an agent file's body with its model and tools read from the frontmatter. graph-info-parser splits the slice into chunks, graph-curator keeps the ones worth keeping and finds cited evidence, graph-keeper writes both to the run's graph. Stages pass files (`.slice`, `.parsed`, `.kept`, `.curated`) under the keeper dir and each stage is granted scriptorium with `--add-dir`. The done cursor moves only after graph-keeper succeeds, or after a round with nothing to write. A failed stage logs to `<session>.log`, leaves the cursor where it was (the next chain cuts the same slice again), leaves its input on disk, and records a `curation_failure` node in the run's graph via lib/mark_curation.py. Exports `AMANUENSIS_KEEPER`, which is what lets its agents through knowledge_graph_guard.sh.

### task/lib/drain_transcript.py
NOT REGISTERED -- `drain_transcript.py <transcript> <cursor_file> <log_file>`. Appends the transcript since the byte cursor to the run log as plain text (`USER:`, `ASSISTANT:`, `CALL <tool>:`, `RESULT:` lines), then moves the cursor. The log holds the text, so a slice is never lost. A crash between the two writes logs a part twice, never zero times. Leaves out thinking, sidechains, skill instruction turns and bookkeeping records. Holds back a half-written last line.

### task/lib/slice_log.py
NOT REGISTERED -- `slice_log.py <log_file> <done_file> <out_file> [min_chars]`. Writes the run log from the done offset to the end as the chain's slice, and the end offset to `<done_file>.pending`. Never touches the done file: curate_chain.sh moves pending over it after graph-keeper succeeds. Exits 1 and writes nothing under `min_chars` (default 400) so small state hops pile up.

### task/lib/bash_writes.py
NOT REGISTERED -- `bash_writes.py < command` prints why a Bash command looks like a file write, or nothing. Flags redirects to a file, tee, cp/mv/rm/touch/mkdir and the like, in-place sed/perl, find -delete, xargs of a write command, and inline python/node or heredoc code that calls a write API. Writes under /tmp and to /dev/null pass, and quoted text and heredoc bodies are not read as shell. A heuristic on text: it cannot see a write made by a script the command runs. Called by task/allowed_actions_guard.sh.

### task/lib/mark_curation.py
NOT REGISTERED -- `mark_curation.py <graph> <task_id> <stage> [at]`. Adds a `curation_failure` node (text, stage, at) with a belongs_to edge to the task node. The id carries stage and at, so one failure at one place is recorded once. skills/task/fsm/runtime.py counts these nodes and says so each time it shows or moves a state. Run by the chain and by curate_graph.sh, never by a model: the graph guard would deny it.

### task/test_hooks.py
NOT REGISTERED -- plain assert script driving allowed_actions_guard, state_transition_guard, stamp_approval, knowledge_graph_guard, auto_scaffold_run, drain_transcript, slice_log and curate_graph (with a stub `claude` on PATH, so the chain runs with no model; also the move into `end` and the skip markers) against a scratch run under a temp SCRIPTORIUM_ROOT, fed the payload fixtures in task/fixtures/ (documented shapes, not captured from a live session).

### task/test_perms.py
NOT REGISTERED -- plain assert script for the tool limits of a /task run. Drives allowed_actions_guard.sh over every state in the machine file (Edit, Write, AskUserQuestion and a Bash write in each, the full tool sweep once per distinct tool list), the cases where the guard stands aside (other session, not v3, finished run, garbage input), and a table of Bash commands that are and are not writes.

### task/fixtures
NOT REGISTERED -- hook payload fixtures (ask_approved, ask_declined) for test_hooks.py. Each carries a `_provenance` note; replace with real captures before trusting the field names.

