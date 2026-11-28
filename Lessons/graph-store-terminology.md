# Three JSON stores, three names — don't conflate them

This repo has three stores that look alike (all under `assets/`, two of them
literally share `graph.py`'s `Node`/`Edge`/`Graph` shape). Use these exact
terms:

- **repo index** — `index/` → `assets/repo_index/<project>.json`. A
  structural map of the *code itself*: files, classes, functions, variables,
  and calls/extends/uses edges between them. Not task-scoped. Clean rebuild
  every run (old contents fully replaced), so it reflects current code
  state, never history.
- **task graph** — `knowledge_graphs/` → one per `/task` run:
  `currGraph<NNN>.json`, `<NNN>` assigned when the graph is scaffolded,
  under a repo's own `Lectern/<project>/tasks/graphs/` while the run is
  live.
  This one *is* temporary: created fresh at the start of `intake`, holds
  that run's own working record (`task`/`question`/`idea`/`documentation`/`code`
  nodes), and gets archived — moved to scriptorium's
  `Shelves/tasks/<project>/<YYYY-MM>/graphs/`, renamed to the run's slug —
  when `land` closes the run out.
- **knowledge graph** (the overarching one) — `knowledge_graphs/` → one per
  project, persistent, in scriptorium's Persistent tier:
  `Persistent/knowledge_graphs/<project>.json`. Never
  archived or deleted — no defined "done" moment for it, it just
  accumulates. Holds only *promoted* facts, not per-run narrative:
  `solution` nodes (with `reinforcement_count`) plus a copy of each
  `question` node they answer. This is what makes cross-run reinforcement
  possible — a solution reached once is recognized again from any later
  `/task` run on the same project.

The task graph and the repo index share `graph.py`'s JSON shape
(`Node`/`Edge`, free-form `type`/`attrs`) but are unrelated data in separate
stores — a resemblance in format, not in purpose or lifetime. Full schema:
`skills/task/taskgraph/SCHEMA.md`.
