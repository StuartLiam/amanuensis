---
name: task
description: Structured approach for completing a large unit of code/architecture work — scope it, design it, implement in tracked steps, then verify. Use when the user says "/task <description>" or asks for a tracked, ladder-disciplined implementation plan for a larger change.
---

A `/task` is a unit of work. A unit can contain smaller units of work but does not always. Invoking the `/task` command flags a request to identify the unit of work and every sub-unit it contains. Then act on those discrete units to complete the original `/task` work.
$ARGUMENTS

## Format

Write commands where possible. Write direct and to-the-point reports where possible. Keep descriptions descriptive and objective. Keep sentences short and whole. Commas are almost never needed outside of lists. Most compound sentences can just be 2 sentences. No fancy language. Be sharp. Be direct. Be kind.

## Directive

Before you write, generate, or respond to anything in this task:

Consider what the user wants. Consider why the user wants it. Consider what
it achieves for the user. Consider what the user will use it for.

This applies every time, to everything. No exceptions.

## The ladder

Climb this ladder for every piece of the deliverable. Stop at the first rung that holds. Understand the problem first. The ladder shortens the solution. It never shortens the reading.

1. Does this need to exist at all? Speculative need means skip it. Say so in one line. (YAGNI)
2. Already in this codebase? Reuse the existing helper, util, type, or pattern. Re-implementing what's a few files over is the most common slop.
3. Stdlib does it? Use it.
4. Native platform feature covers it? Prefer the framework, DB, or OS-level equivalent over app code.
5. Already-installed dependency solves it? Use it. Never add a new one for what a few lines can do.
6. Can it be one line? One line.
7. Only then: the minimum code that works.

## Rules

These hold across every state of a `/task` run, whichever state the run is in.

- No unrequested abstractions. No interface with one implementation. No factory for one product. No config for a value that never changes. No scaffolding "for later."
- Deletion over addition. Boring over clever.
- Bug fix means root cause, not symptom. Grep every caller before editing. One guard in the shared function beats a guard in every caller.
- Never simplify away input validation at trust boundaries, error handling that prevents data loss, security measures, accessibility basics, or anything the user explicitly asked for. If the user insists on the fuller version, build it. No re-arguing.
- Mark a deliberate corner cut with a known ceiling (global lock, O(n²) scan, naive heuristic) with a `ponytail:` comment naming the ceiling and the upgrade path.

## How a run works

A run is a walk through a state machine, `skills/task/fsm/v3/state_machine_v3.jsonl`. Nodes are states. Edges are the moves allowed between them. Each state has its instructions in `skills/task/fsm/v3/states/<state>.md`. `hooks/task/auto_scaffold_run.sh` creates the run's task graph the moment `/task` starts, with the run in `start`. The session id is in the SessionStart context.

```
python3 ${CLAUDE_PLUGIN_ROOT}/skills/task/fsm/transition.py --session <session-id> --show
python3 ${CLAUDE_PLUGIN_ROOT}/skills/task/fsm/transition.py --session <session-id> <state> [--because <node id>]
```

`--show` prints the current state, its instructions, the tools it allows and the moves out of it. A move prints the same for the new state. Start with `--show`, do the state's work, then move. `transition.py` is the only way to change state.

- **Only listed moves.** A move needs an edge from the current state. A refusal names the moves you have.
- **`when` is yours to judge.** An edge with a `when` says when to take it. Nothing checks it, so read it.
- **Reopening needs a reason.** An edge that goes back names a cause and needs `--because <node id>`: the id of a node that shows why, such as a `move:...`, `answer:...` or `lookup:...` node from the run.
- **Human states need an answer.** A state with `human` is left only after you ask with `AskUserQuestion` and the user answers. A hook records the answer. You cannot record it yourself.
- **A loop that keeps coming back stops.** The third entry into a state goes to that branch's `blocked` state instead (exit code 3). Ask the user there. An edit that sends the run back to the check, and the next step of an execution loop, start a fresh count.
- **Tools are limited per state.** `hooks/task/allowed_actions_guard.sh` denies a tool the state does not list. Only the states that make changes may `Edit` or `Write`. Changing that is a machine-file edit.

### Branches

`start` → `determine_repo_type` (`M-determine-repo-type`) → `repo_*` → `classify` (`M-estimate-complexity`) → `class_<n>`. A branch that finds the task is a different size goes back through `reclassify`.

| Class | Branch | Shape |
|---|---|---|
| 0 trivial | `trivial_*` | frame, look, baseline, do, check, scope, docs, lint, report, accept |
| 1 simple | `simple_*` | as trivial, with a Treatise lookup after frame and an execution sub graph (plan, approve, step and verify in a loop) in place of do |
| 2 routine | none yet | goes to `unbuilt`, which asks the user to reclassify or abandon |
| 3 complex | `complex_*` | Atelier first (next item, options, claim), then as simple, with a Treatise recheck after the check |
| 4 open-complex | none yet | goes to `unbuilt` |

A branch ends in `end@<branch>` and then `end`, or in `abandoned@<branch>`. Nothing is archived or promoted at the end yet.

### Engines

Treatise (conventions) and Atelier (design work) are separate repos, optional, and reached only through `clients/lookup.py` and `clients/atelier.py`, which sit on `clients/engines.py`. With neither installed a run behaves as if they did not exist: each engine state has a skip state that records the reason. Each call leaves a `lookup` node in the run's graph.

## Run graph

The run's graph is `currGraph<NNN>.json` under scriptorium's `Lectern/<project>/tasks/graphs/`. It holds the `task` node (whose `current_state` is a machine node id, and `repo_type` once known), the `origin` node with the user's request, a `move` node per transition (it and each `lookup` node `belongs_to` the task), an `answer` node per answered question, and whatever the engines recorded (`lookup`, `constraint`, `documentation`, `option`). What the run learned is written by the curation chain, not by you and not by a state: after each move, `hooks/task/curate_graph.sh` starts `graph-info-parser`, `graph-curator` and `graph-keeper` in the background on the transcript since the last move. They add `idea`, `documentation`, `constraint` and `question` nodes. Do not write those yourself: only the chain may run `create.py`/`update.py` on a run graph. The chain reads the run's log, `Lectern/<project>/tasks/logs/<slug>.log`, and moves its cursor only after the graph took the slice. When the chain fails or cannot start, it leaves a `curation_failure` node, and `transition.py` prints a `curation:` line. Read that line: the graph is missing what the failed slice covered. `hooks/guards/knowledge_graph_guard.sh` denies a raw Read, Edit or Write of it, and any Bash command touching it outside the sanctioned scripts. Graph files are JSON Lines through `graph.py`. Nothing moves a finished run's graph anywhere.

Node `text` states one atomic fact. `knowledge_graphs/create.py` and `update.py` reject a text that bundles several. `taskgraph/SCHEMA.md` and `taskgraph/knowledge_graph_primitives.jsonl` describe the persistent project knowledge graph's types. They predate v3 and nothing in a run reads them.

## Layout

This folder groups its files by concern. Add new files to the matching folder, or start a new concern folder rather than adding to the top level. `SKILL.md` stays the only file at the top.

- `fsm/` — `transition.py` (the CLI), `runtime.py` (the checks and the move), `record_answer.py` (run only by the AskUserQuestion hook), their tests, and `v3/`: the machine, its primitives, the per-state instructions in `states/`, and the design stubs.
- `clients/` — the optional engines: `engines.py` (never raises), `lookup.py` (Treatise), `atelier.py`, `fixtures/` (captured Treatise output and stub binaries), and their tests.
- `taskgraph/` — `new_taskgraph.py` (scaffolds a run) and its test, plus the knowledge graph schema docs.
- `lib/` — shared code, currently `_scriptorium_root.py`. Scripts add `lib/` to `sys.path` themselves.
- `docs/` — design notes that no script reads: `SCHEMA_REVIEW.md`.
- `run_tests.sh` — runs every test.
