---
description: Machine skill (M-prefix — called from other skills, not usually by a user directly). Scans a repo and writes a scope-qualified symbol graph (files, classes, functions/methods, variables at every scope, and calls/extends/instantiates/uses edges between them) as its own JSON file, using the graph.py data structure but a separate store from M-knowlage-graph. Invoke when another skill needs a structural index of a repo instead of hand-written notes.
---

M-prefix means this skill exists to be called *from* other skills' instructions (e.g. "call `M-index-repo` to find out what kind of repo this is"), not something a user types directly. It's a thin wrapper around scriptorium's `${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/lib/index/index_repo.py` and doesn't reimplement any of its parsing logic. `index/` is its own folder there, a sibling of `knowledge_graphs/` — the indexer only depends on `knowledge_graphs/graph.py` as a library (the `Graph` class), it isn't part of that feature. Both moved out of this plugin since neither is amanuensis-specific.

## Setup (one-time)

`index/langs/python.py` and `index/langs/csharp.py` parse with real tree-sitter grammars (`tree-sitter`, `tree-sitter-python`, `tree-sitter-c-sharp` — the same packages, same version ranges, graphify itself uses). Before the first run: `pip install -r ${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/lib/index/requirements.txt`. `index_repo.py` fails fast with that exact command if the packages aren't importable, rather than a bare traceback — it never installs anything on your behalf.

## Steps

1. Resolve `repo_root`: caller-supplied path, else `git rev-parse --show-toplevel`, else `pwd`.
2. Call the `M-determine-repo-type` skill on `repo_root` to get `repo_type`.
3. Resolve the output file: caller-supplied path, else `${CLAUDE_PLUGIN_ROOT}/assets/repo_index/<project-name>.json` where `<project-name>` is the basename of `repo_root`. This is a separate store from `M-knowlage-graph`'s `Persistent/knowledge_graphs/` in scriptorium — the index and the knowledge graph are unrelated data, they just happen to reuse the same `graph.py` JSON shape.
4. Run, with cwd `${SCRIPTORIUM_ROOT:-/home/user_1/Documents/Code/scriptorium}/lib/index/`:
   `python3 index_repo.py <repo_root> <repo_type> <output_file>`
5. Report the printed `indexed N files, M symbols, K connections -> <file>` line back to whatever called this skill.

## What gets indexed

One `file` node per file under `repo_root` (`.git`, `__pycache__`, `.venv`/`venv`, `node_modules`, `.godot`/`.import`, `dist`, `build` are skipped).

Everything below the file level is a scope-qualified `class`/`function`/`variable` node, not just one flat symbol per file. Ids are a dotted parent chain after `rel::`: a module-level class is `file.py::Foo`, a method is `file.py::Foo.method`, a class attribute is `file.py::Foo.x`, a local variable is `file.py::Foo.method.x`, and so on for nested classes/functions to any depth. A `defines` edge connects every parent to its child (file→class, class→method, method→local var, ...), so `query.py file <id>`/`query.py connections <id>` work identically on a file id or a symbol id — walking `defines` from a class id returns that class's own methods/attributes.

Symbol and reference extraction is per-language, in `index/langs/`. A `repo_type` maps to a *list* of language modules (a `godot` repo mixes GDScript and C#; `unity` is C# only):

- **`python`**: real `tree-sitter-python` grammar. Classes, functions/methods, and variables at every scope (module/class-attribute/local, including `self.x =` promoted to a class attribute of the enclosing class) are indexed. Loop-target names (`for x in y`) and comprehension-bound names are **not** indexed — high frequency, no query value. A real grammar means multi-line signatures, nested generics, and every other syntactic shape parse exactly right; there's no parser-quality ceiling left to document here.
- **`unity`/`godot`'s C# half** (`.cs`): real `tree-sitter-c-sharp` grammar. Classes/structs/interfaces/records, methods (including constructors), fields, and auto-properties (`Type Name { get; set; }`) are indexed, plus local variable declarations inside a method body. Allman-style bracing (the opening `{` on its own line) is a non-issue for a real grammar — a method/class body's extent comes straight from the parse tree. `using` directives still aren't resolved to files — C# namespaces don't map to file paths the way a Python package or a GDScript `res://` path does — so cross-file resolution for C# leans entirely on the repo-wide class-name lookup below (same mechanism GDScript's bare `extends Name` uses).
- **`godot`** (`.gd`): regex + an indentation scope stack — no tree-sitter GDScript grammar exists as an installable PyPI package (checked directly: `tree-sitter-gdscript`, `tree-sitter-gdscript-ng`, `tree-sitter-godot` all 404; graphify itself, which integrates 25+ languages via tree-sitter, has no GDScript support either, for the same reason). `var`/`const` at class level, in a function, or `self.x = ...` all become `variable` symbols scoped to the right parent; a `const X = preload("res://...")` also becomes an import alias so `X.method()`/`X.new()` resolve cross-file. Known limitation, unique to this one extractor: multi-line signatures aren't handled — each construct must fit on one line.
- **`claude-code-plugin`**: mapped to the `python` extractor — this repo type is commonly Python without a `pyproject.toml`/`setup.py`/`requirements.txt` (what `M-determine-repo-type`'s `python` check requires), which would otherwise get zero symbols despite having real Python source. This plugin's own repo is an example.
- **any other repo type**: no symbols, files only — add a module to `index/langs/` and wire it into `LANG_MODULE_NAMES` in `index_repo.py` when a repo of that type actually needs it. `rust`/`go` are recognized `repo_type`s with no extraction yet.
- **plaintext (`.md`)**: no symbols, but markdown links (`[text](path)`) that resolve to a file in the repo become `links` edges (`confidence: "ambiguous"`, `confidence_score: 0.3`) — runs on every `.md` file **regardless of repo_type**, since docs connect the same way no matter what language the code around them is.

Reference edge types, beyond `defines`:

- **`imports`** (file→file, Python only): `import`/`from...import` when the module resolves to a file in the repo.
- **`preloads`** (file→file, GDScript only): every `preload`/`load("res://...")`, const-bound or not.
- **`extends`** (class→class, class→file when the target file has no class of its own, or class→an `external` stub node — see below): same-file base, an import/preload-alias-resolved base (specific symbol or file fallback), or a direct literal path (`extends "res://plain_script.gd"`) that resolves — all `"extracted"`. Resolved via the repo-wide class-name fallback (below) — `"inferred"`. Unresolved anywhere — an `external` stub node, `"ambiguous"`. `extends` is the one relation kind that never silently drops a reference.
- **`calls`** / **`instantiates`** (scope→function or scope→class — split by what the resolved target actually is): a same-file call, an explicit `self.`/`this.` call, or a call resolved through a real import/preload alias — all `"extracted"`. GDScript's `X.new()`/C#'s `new X()` resolved by name via the repo-wide class lookup — `"inferred"`. There is **no** repo-wide name fallback for plain `calls` (only for `extends`/`instantiate`/`uses`) — function/method names collide too often (`__init__`, `get`, ...) and a blind fallback there would drown the signal this index exists to provide. A call through an unrecognized receiver (an untyped local variable, an unaliased attribute chain) can't be resolved without real type inference and is dropped, not guessed.
- **`uses`** (scope→class, from type annotations — Python annotations, GDScript typed `var`/params, C# field/property/local/param types): resolved via same-file, alias, or the repo-wide fallback — always `"inferred"`, **never** `"extracted"`, since a type annotation is inherently softer evidence than a direct call/instantiation even when it resolves cleanly. Unresolved — dropped, no `external` stub (unlike `extends`).

A reference that doesn't resolve to anything in the repo at all is dropped: no edge, no placeholder node — **except `extends`**, which gets an `external` stub node instead (below). `defines` edges aren't confidence-tagged — they're already unambiguous same-scope matches.

### Confidence rubric

Every non-`defines` edge carries `confidence` (`"extracted"` / `"inferred"` / `"ambiguous"`) and a numeric `confidence_score`:

| Case | Tag | Score |
|---|---|---|
| Same-file resolution (`calls`/`instantiates`/`extends`) | extracted | 1.0 |
| Import/preload-alias resolution (specific symbol or file fallback) | extracted | 1.0 |
| Literal-path `extends "res://x.gd"` resolved directly | extracted | 1.0 |
| `imports`/`preloads` file→file edges | extracted | 1.0 |
| `uses` resolved to a unique symbol (same-file, alias, or repo-wide) | inferred | 0.95 |
| Repo-wide unique bare-name match (`extends`/`instantiates`), no import evidence | inferred | 0.85 |
| Markdown `links` | ambiguous | 0.3 |
| `extends` target unresolved anywhere → `external` stub node | ambiguous | 0.3 |

Import/preload-alias resolution outranking a repo-wide guess, and `uses` always landing below `extracted` even when certain, both mirror graphify's own rubric (`GRAPHIFY_REVIEW.md`, repo root) rather than a value picked in isolation.

### The repo-wide bare-name fallback and its tie-breaker

`extends`/`instantiates`/`uses` (never `calls`) fall back to a repo-wide `name -> [candidate ids]` index (any class whose name matches, or a GDScript `class_name` file alias) when nothing else resolves the name. When more than one candidate matches, a tie-breaker (mirroring graphify's `disambiguate_ambiguous_candidates`, its issue #1553 "god-node" fix) narrows it: prefer non-test-file candidates over test files (a path segment `test`/`tests`/`spec`, or a filename matching `test_*`/`*_test.*`) — unless the referencing file is itself a test, which prefers a same-file test candidate first — then prefer whichever candidate's file shares the most leading path segments with the referencing file. If exactly one candidate survives, it resolves as `"inferred"`. If the collision survives both tie-breakers, it stays genuinely ambiguous: `extends` gets the `external` stub treatment, `instantiates`/`uses` drop silently.

### `external` stub nodes

`extends` only. When a base-class reference resolves to nothing anywhere in the repo (a stdlib/engine/library type like `Exception`, `Node`, `MonoBehaviour`), a node is created — `id="external::<raw name>"`, `type="external"`, `label=<raw name>`, one per distinct name shared across the whole run — and an `"ambiguous"`/`0.3` `extends` edge points to it. This is the one relation that never silently loses information: losing a class's only base loses its entire hierarchy, which is a bigger loss than a dropped `calls`/`instantiates`/`uses` reference (each usually one of many). `query.py node <file> --type external` lists every stub a run created.

### Analysis (`index/analyze.py`, exposed via `query.py`)

- `god_nodes(graph, top_n)` — real symbols (never `file`/`external`) ranked by degree. `query.py god-nodes <file> [--top N]`.
- `import_cycles(graph, max_length)` — circular `imports`/`preloads` dependencies at the file level, DFS-based, shortest first. `query.py cycles <file>`.
- `graph_diff(old_graph, new_graph)` — new/removed nodes and `(source, target, type)` edges between two index runs, plus a one-line summary. `query.py diff <old_file> <new_file>`.

No community detection, no "surprising connections," no fuzzy entity dedup — those solve problems specific to graphify's LLM-extracted, multi-producer graph (see `GRAPHIFY_REVIEW.md`'s "confirmed out of scope" section for why each doesn't apply here).

## Querying (`index/query.py`)

- `query.py file <index_file> <id>` — a node plus what it directly defines (one level).
- `query.py connections <index_file> <id>` — every edge touching this id, either direction.
- `query.py node <index_file> [id] [--type X]` — a single node by id, or every node (optionally filtered by `type`) when `id` is omitted.
- `query.py god-nodes <index_file> [--top N]`, `query.py cycles <index_file>`, `query.py diff <old_file> <new_file>` — see Analysis above.

Re-running is a clean rebuild: every node/edge this script writes carries `indexed_by: "M-index-repo"` in `attrs`, and each run drops all of those before re-adding fresh results. Anything else already in the output file is left alone — in practice there shouldn't be anything else there, since this file is only ever written by this skill.

## Out of scope

`python`, `godot`, and `csharp` (used by both the `godot` and `unity` repo types) have real symbol/reference extraction today. Extending to another language means adding a module to `index/langs/` and wiring it into `LANG_MODULE_NAMES` in `index_repo.py`, not editing an existing one — `rust`/`go` are recognized repo types with no extraction yet.

Known limitations, accepted rather than chased: GDScript's regex extractor can't handle a multi-line signature (Python/C# have no such limit — real grammars); cross-file call resolution never does type inference — only a real import/preload alias or (for `extends`/`instantiation`/`uses` only) a repo-wide class-name match, narrowed by the tie-breaker above, is followed; the tie-breaker itself can still leave a genuine collision unresolved, which is the intended outcome, not a bug to chase further.
