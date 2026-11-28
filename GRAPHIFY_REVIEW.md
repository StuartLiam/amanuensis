# graphify review

What this is: a review of `graphify` (Graphify-Labs/graphify, `~/Documents/Code/graphify`
on this machine), originally done to inform this repo's `index/` code indexer
(built to the spec in `skills/M-index-repo/SKILL.md`). `index/` is still here
and maintained — this review stands on its own as a record of what graphify
actually does and the lessons in it, kept for `index/`'s own upkeep and for
any other work that touches similar ground.

Written after two earlier passes that only sampled 2-3 files each and produced
no artifact. This one covers every major module in `graphify/*.py`, its test
suite's behavioral contracts, its changelog's real production bugs, and one
full worked example — either by direct read or by grep across the whole file
for every `NOTE`/issue-number comment.

## The pipeline

```
detect() -> extract() -> build() -> cluster() -> analyze -> report/export
```

- `detect.py` scans a directory and buckets files by category (code/doc/paper/image).
- `extract.py` (6959 lines) is the core: per-language tree-sitter extraction,
  producing `{nodes, edges}` dicts. Every class/function/import/call becomes a
  node or edge with a deterministic id and a confidence tag.
- `build.py` (2058 lines) turns one or more extraction dicts into an `nx.Graph`
  (or `DiGraph`), handling id collisions, edge dedup, and incremental merge.
- `cache.py` (1561 lines) is a SHA256 content-hash cache with a stat-based
  fastpath, so a re-run only re-extracts changed files.
- `cluster.py` runs Leiden community detection.
- `analyze.py`, `report.py`, `export.py`/`exporters/*.py`, `serve.py`,
  `wiki.py`, `watch.py` are all downstream: god nodes, surprising connections,
  the human-facing `GRAPH_REPORT.md`, seven export formats, an MCP server, and
  a file-watcher.

A lightweight indexer built against this repo's own conventions (stdlib `ast`
for Python, regex + a scope stack for GDScript/C#, no stdlib parser exists for
either, no tree-sitter, no networkx, no LLM pass) would only overlap with the
first three stages. Everything below is read through that lens: what graphify
learned the hard way that would transfer to a much smaller tool, and what
doesn't transfer because the constraints are genuinely different.

## What would transfer directly

**The id-normalization lesson** (`graphify/ids.py:50-93`, `normalize_id`).
graphify iterates `casefold` then NFKC-normalize *to a fixpoint*, casefold
first, because a single-pass `NFKC(casefold(s))` is not idempotent or
caseless-stable — casefold can expand a character into a base letter plus a
combining mark (`İ` -> `i` + U+0307), and NFKC can then recompose that mark
differently than it would have on the raw input. Their concrete counterexample
is a Greek ypogegrammeni (U+0345) followed by a combining accent. Only
relevant to a scheme whose ids are minted from labels that get
compared/merged across producers (AST + LLM); a scheme with one deterministic
producer per file doesn't hit this failure mode.

**EXTRACTED-vs-INFERRED as a general shape.** Every cross-file/member-call
resolver in `extract.py` (there are ~6 near-identical ones, one per language:
Swift, Python, TypeScript, C++, C#, Java, ObjC) follows the same rule: import
evidence -> higher confidence, same-name-with-no-evidence -> lower confidence.
A coarser two-tier `extracted`/`ambiguous` tag (no numeric `confidence_score`,
no discrete rubric) is the same shape at lower resolution. See "Confirmed, not
adopted" below for the rubric itself.

**Keep-first edge dedup.** `build.py:574-594`, `dedupe_edges`: collapses exact
parallel `(source, target, relation)` edges, first occurrence wins. graphify's
own comment: "duplicates accumulate and edge counts become non-deterministic
across build modes... deduping on the connectivity identity is
zero-signal-loss and restores idempotency" (#1317). Real bug class worth
guarding against in any indexer where the same fact can be discovered twice
(a variable reassigned in one scope, a call site matched by more than one
extraction pass) — one keep-first pass on `(source, target, type)` right
before saving is cheap and fully general.

**The "phantom external import" bug family.**
`tests/test_phantom_external_import.py` (#1638) locks in a real production
bug: an unresolved external package import (`import colors from
"tailwindcss/colors"`) used to alias onto an unrelated same-named *local*
file (`colors.py`) via a bare-stem fallback index, producing a confident
cross-language phantom edge between two unrelated files. The general lesson:
an import-alias table must only ever register an alias when the target
resolves to a real file on disk — never fall back to matching an external
name against a local file's bare stem/last path segment.

**The "shadow" bug family.** graphify's changelog shows six separate fixes
for the same root cause (0.9.44's #2752/#2757 and five siblings):
catch-binding, arrow-function-param, for-of-binding, external-import,
function-expression, and nested-closure forms of one bug — a same-file
bare-name match for an unqualified call fired even though a *local* variable/
parameter of that name shadows the real target, producing a false edge. Six
independent fixes for one root cause is strong evidence this is the single
most common false-positive source in this class of tool, not a hypothetical
edge case. Any flat, whole-file `label -> symbol` lookup used to resolve bare
calls needs at least a bounded version of this guard: before accepting a
bare-name match, check whether a local variable/parameter with that exact
name is visible at the call site (walking the enclosing-scope chain), and if
so, drop the ref instead of guessing. Full scope-chain tracking across every
binding form per language (what graphify's six fixes add up to) is real added
complexity; the bounded version closes the common case with data any
scope-qualified symbol table already has on hand.

## What doesn't transfer, and why

Each of these was read (not assumed) and solves a problem specific to
graphify's heavier architecture:

- **`dedup.py`'s fuzzy entity-resolution pipeline** (979 lines: MinHash/LSH
  blocking, Jaro-Winkler scoring, an optional LLM tiebreaker). Exists
  entirely for graphify's LLM-extracted concept/document/rationale nodes,
  where two different extraction passes can independently mint two nodes for
  the same real-world entity under slightly different labels. It explicitly
  excludes code nodes from label-based merging (`_is_code` gate, #1205: "code
  is keyed by ID, never by label"). Irrelevant to any indexer with no LLM
  extraction pass and no natural-language entity concept — a structural
  symbol keyed by a collision-proof id doesn't have this problem.
- **`extractors/resolution.py`'s `_disambiguate_colliding_node_ids`**
  (655-800): salts colliding node ids with a hash of their source path.
  Exists because graphify's ids can collide across *different producers*
  (AST + LLM + cross-file merge can each mint the same id for genuinely
  different entities). An id scheme with exactly one producer per file
  (e.g. `<rel_path>::<dotted.symbol>`) is collision-proof by construction:
  two different symbols can only share an id if they really are the same
  file+scope+name, which is either a real duplicate or invalid source.
- **Leiden community detection (`cluster.py`) and everything downstream of
  it** (god nodes, surprising connections, suggested questions, community
  reports). Only relevant to a tool aiming at human-facing exploratory
  reports rather than programmatic structural lookup.
- **SHA256 incremental caching (`cache.py`, 1561 lines)**: a real,
  carefully-tuned system — stat-based (size+mtime) fastpath before a full
  hash, root-relative path salting so the same file under two roots gets two
  digests, markdown-frontmatter exclusion so metadata-only edits don't
  invalidate the cache. Worth the cost only when extraction itself is
  expensive (tree-sitter across a huge corpus, or paid LLM calls) — a
  stdlib-`ast`/regex pass over a repo the size of graphify itself runs in
  about 1.1 seconds, two-plus orders of magnitude cheaper than what this
  cache is optimizing away, so a clean full rebuild each run is a reasonable
  simplification instead.
- **All seven export formats, `serve.py`'s MCP surface, `wiki.py`,
  `watch.py`**: presentation and integration layers, not extraction/
  resolution. Only worth building once there's an actual consumer for a
  human-facing graph view, an MCP server, or a file-watcher.
- **C#'s namespace/using-scoped resolver** (`extractors/csharp.py`'s
  `CsharpNameResolver`, a three-valued "in-scope hit / decisively ambiguous /
  unknown-try-looser" verdict). Real namespace/using-directive resolution is
  a meaningfully bigger lift than a repo-wide bare class-name lookup; the
  latter is weaker (no scoping at all) but a lot cheaper to build.

## Confirmed, not adopted

**The discrete INFERRED confidence rubric.** `tests/test_confidence.py`
enforces a specific rubric: `AMBIGUOUS <= 0.4`, INFERRED drawn from a fixed
set `{0.55, 0.65, 0.75, 0.85, 0.95}` ("never use 0.5 as a default" — the
project apparently regressed to a flat 0.5 default once and fixed it as
issue #2813). A coarser two-value `extracted`/`ambiguous` tag with no numeric
score is a legitimate simpler alternative, just less granular.

Also worth noting as a real design fork: graphify treats import-resolved
calls as full `EXTRACTED`/1.0 ("import evidence is proof"), reserving the
degraded tier for a *bare* name matched with zero import evidence at all
(`symbol_resolution.py:resolve_python_import_guided_calls` vs
`resolve_cross_file_raw_calls`). A scheme that instead tags *all*
cross-file resolution (including import-alias-resolved) as merely
"ambiguous" is a real, defensible divergence from the more battle-tested
reference — worth being a deliberate choice rather than an accident either
way.

## Two more evidenced findings

**Ambiguous multi-candidate name matches should drop, not fan out.**
`symbol_resolution.py`'s `resolve_cross_file_raw_calls` documents a hard-won
rule (#1553, "god-node" fix): a bare name matching multiple candidates gets a
tie-breaker (`disambiguate_ambiguous_candidates`: non-test-file preference,
then path proximity) or is dropped entirely — never fanned out to every
match. A repo-wide bare-name fallback that instead creates one edge per
collision will flood common names ("Base", "Manager") with near-useless
edges in any large repo. graphify's actual tie-breaker was not analyzed in
depth here; "drop when ambiguous" alone is the cheap half of the fix and
already prevents the flood.

**Drop vs. stub node for an unresolvable base class.** graphify's own top
self-identified issue on a real corpus (`worked/httpx/review.md`, "Issue 1
(CRITICAL)"): when a class inherits from a name not defined anywhere in the
corpus (`class RequestError(Exception)`), the whole `extends` edge is
silently dropped because `Exception` was never registered as a node — losing
an entire exception hierarchy in their test run. Their own recommended fix:
"create stub nodes for external base classes... rather than dropping the
edge." Their current code partially took this path — `extractors/csharp.py`'s
"sourceless stubs"/`_dangling_stub_id` mechanism — but not uniformly across
languages.

A policy of dropping any reference that doesn't resolve to a real repo node
("no edge, no placeholder node") is simple and avoids fabricating structure,
but this is a real, evidenced case against applying that uniformly:
`extends` specifically is where losing "this class inherits from X" is a
bigger loss than losing an unresolvable `calls`/`uses` reference — a class
typically has very few bases, so dropping its only external base loses the
whole hierarchy, where a dropped call is one of many. A stub/external node
kind is a genuine scope increase (a node that isn't a real repo symbol), not
a free upgrade — worth weighing deliberately rather than defaulting either
way.

## The honest ceiling

`worked/httpx/review.md` is a full self-evaluation graphify ran on its own
early output against a real (synthetic but realistic) corpus. Its most
important line, unrelated to any specific bug: "the AST-only pipeline has a
fundamental ceiling... structural extraction alone captures at most 25-30% of
the interesting relationships in a Python codebase... producing a
structurally correct but semantically thin graph." That's graphify's own
tree-sitter-based, far more thorough structural pass — any lighter regex/AST
pass has at least as low a ceiling, likely lower.

The right way to understand any tool in this class: a fast, honest
structural skeleton, not a substitute for reading code when nuance matters.
Worth stating explicitly so it isn't quietly forgotten the next time
something like this gets built or reached for.

## Second pass: applying this to the task knowledge graph

`knowledge_graphs/` (the CRUD layer under `assets/knowledge_graphs/<project>.json`,
first consumed by `skills/task`) is a second, differently-shaped graph in
this repo: one producer (Claude, one CRUD call at a time) instead of
multi-language mechanical extraction, small per-task scope, and a
human-judgment disambiguation step (the reinforcement check, `task`'s
own convention) that graphify solves algorithmically with fuzzy matching.
Re-running the same "what transfers" question against this consumer:

**Transferred:**
- **Keep-first edge dedup**, but enforced at the root instead of as a
  pass. `Graph.add_edge()` (`knowledge_graphs/graph.py`) is now idempotent
  on `(source, target, type)` — a repeat call is a no-op, attrs discarded,
  same connectivity-identity policy as graphify's `dedupe_edges` (#1317).
  This replaces `index/index_repo.py`'s own inline keep-first pass (dead
  code once insertion itself can't produce a duplicate) and, as a side
  effect, gives every `create.py edge` call in task the same guarantee
  for free — a retried step can't double up a `belongs_to`/`answers` edge.
- **God-nodes-in-reverse, as a workflow.** graphify ranks by degree to find
  the core abstractions in a large graph. task's graph is small and
  scoped per run (`belongs_to` ties every node to its `currSteps<NNN>` id),
  so the useful direction is the opposite: a `question` node with zero
  incoming `answers` edges at close-out is unresolved — the completeness
  signal originally motivating this second pass. A generalized
  degree-ranking script would be over-engineering at this scale; the
  existing `read.py` verbs already answer it in two calls, so this landed
  as a `task` Phase 3 step, not new code.

**Didn't transfer, and why:**
- **id-normalization (NFKC+casefold fixpoint)** — one producer minting
  kebab-case slugs one at a time; no cross-producer label collision to
  guard against.
- **Fuzzy entity-resolution (`dedup.py`)** — task already solves this,
  better, with the reinforcement check: Claude's own judgment reading
  existing `solution` nodes before minting a new one, not an approximation
  of that judgment.
- **Id collision salting** — task's ids are collision-proof by
  construction, same argument as index/'s scoped ids above.
- **Leiden clustering** — no exploratory human-facing report use case for a
  graph this small.
- **SHA256 incremental caching** — nothing expensive to cache; every write
  is already a single targeted CRUD call.
- **The extracted/inferred confidence rubric** — task's `text` attrs are
  direct authored statements, not resolved references with varying
  evidence strength.
- **graph_diff-based change tracking** — would need before/after snapshots
  nobody takes, and `belongs_to` edges already give a more precise "what
  did this task add" view for free.

Noticed, not fixed here (out of scope for this pass): task's schema
documents an `about` edge (`code` → `question`/`solution`) that no current
step actually creates.
