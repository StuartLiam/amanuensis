---
description: Machine skill (M-prefix — called from other skills, not usually by a user directly). Wraps the JSON-stored graph CRUD scripts in knowledge_graphs/ (create/read/update/delete of nodes and edges) so a calling skill can persist or query graph data without knowing the scripts' arguments. Invoke when another skill needs to record entities/relationships or look them up.
---

M-prefix means this skill exists to be called *from* other skills' instructions, not something a user types directly. It's a thin wrapper: it calls the existing scripts in scriptorium's `${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/lib/knowledge_graphs/` via Bash and doesn't reimplement any graph logic itself — the library moved out of this plugin since it's generic, not amanuensis-specific.

## Resolving the graph file

The caller may pass an explicit file path — use it. Otherwise default to:

```
${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/Persistent/knowledge_graphs/<project-name>.json
```

where `<project-name>` is the basename of `git rev-parse --show-toplevel` (fallback `pwd`). As with `resources/<project-name>/` in `register_project.sh`, two different repos sharing a basename collide into the same file — not handled here.

This default is the *persistent* graph for a project. A caller that also keeps a *temporary*, run-scoped graph (`task` does — see below) always passes that file's path explicitly; this skill has no opinion on that path, it just operates on whatever `<file>` it's given.

## Operations

Run these with cwd `${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/lib/knowledge_graphs/`, substituting the resolved file path for `<file>`:

- **Create**
  `python3 create.py node <file> <id> [--type T] [--attr k=v ...]`
  `python3 create.py edge <file> <source> <target> [--type T] [--attr k=v ...]`
  Both `<source>` and `<target>` must already be nodes in that file, as must
  a `--belongs-to` target. A wrong id is rejected rather than written as a
  dangling edge, so create the node first if it isn't there yet.
  Bootstraps `<file>` if it doesn't exist yet — this is the only operation that can start a new graph.
- **Read**
  `python3 read.py node <file> [<id>] [--type T]` — all nodes if `<id>` is omitted; `--type` filters that list (ignored if `<id>` is given).
  `python3 read.py edge <file> [--source S] [--target T] [--type T]` — all edges if no filters given.
  `python3 read.py neighbors <file> <id>` — ids of every node connected to `<id>` by any edge, either direction (wraps `Graph.neighbors`).
  Prints JSON to stdout.
- **Update**
  `python3 update.py node <file> <id> [--type T] [--attr k=v ...]`
  `python3 update.py edge <file> <source> <target> [--type T] [--new-type T] [--attr k=v ...]`
  `--type` on an edge update is a filter (which edge to match), `--new-type` is what to set it to.
- **Delete**
  `python3 delete.py node <file> <id>` — also removes every edge touching that node.
  `python3 delete.py edge <file> <source> <target> [--type T]`

Every operation except `read` requires `<file>` to already exist (except `create`, which bootstraps it). Repeated `--attr k=v` flags set multiple attrs; values are stored as plain strings.

A `--attr text=...` on `create`/`update` is checked for atomicity
(`atomicity.py`) and rejected with a reason if it looks like it bundles more
than one fact/statement/question (a semicolon, a dash-joined clause,
multiple sentences, multiple questions). Split a rejected value into
separate nodes instead of working around the message.

## Out of scope

This skill doesn't move anything into scriptorium's `Shelves` itself — a caller that wants a graph archived (`task` does, for its per-run task graph) does that as a plain file move once it decides the graph is done, the same way it archives its own steps file. No CRUD operation here does that move; there's nothing graph-specific about it.

`type`/`attrs` are free-form here on purpose — this skill stays domain-agnostic. `task` is the first real consumer and defines its own node/edge type convention (`task`/`question`/`information`/`solution`/`code`, `belongs_to`/`answers`/`about`) on top of this CRUD layer, split across a temporary per-run graph and a persistent per-project one — see `skills/task/SKILL.md`'s "Knowledge graph" section for that schema, not here.

Report the result of the operation (the printed JSON for `read`, or a one-line confirmation for create/update/delete) back to whatever called this skill.
