---
description: Machine skill (M-prefix — called from other skills, not usually by a user directly). Determines a repo's type from the fixed list this file maintains, checking a JSON cache first so a given repo is only classified once. Invoke when another skill needs to branch on what kind of repo it's running in.
---

M-prefix means this skill exists to be called *from* other skills' instructions (e.g. "call `M-determine-repo-type` to find out what kind of repo this is"), not something a user types directly. Optional arg: a repo path. Default: resolve via `git rev-parse --show-toplevel`, falling back to `pwd`.

## Cache

Classifications are cached at `${CLAUDE_PLUGIN_ROOT}/assets/repo_types.json`, keyed by the repo's absolute root path (not basename — two repos can share a basename):

```json
{
  "/absolute/path/to/repo": { "type": "node", "detected_at": "2026-08-22" }
}
```

1. Resolve the repo root (see above).
2. Read the cache file. Missing file = empty cache, not an error.
3. If the repo root is already a key in the cache, return its `type` and stop. Don't re-detect.
4. Otherwise classify it (below), write the new entry into the cache (create the file if it didn't exist, preserve every other entry already in it), and return the type.

## Maintained repo types

Check in this order, first match wins. This list is the source of truth — when a repo doesn't fit anything below, add a new type and its marker here rather than letting `unknown` quietly accumulate:

1. `claude-code-plugin` — has `.claude-plugin/plugin.json`
2. `unity` — has both `Assets/` and `ProjectSettings/` at the root
3. `unreal` — has a `*.uproject` file at the root
4. `godot` — has `project.godot`
5. `rust` — has `Cargo.toml`
6. `go` — has `go.mod`
7. `python` — has `pyproject.toml`, `setup.py`, or `requirements.txt`
8. `web-frontend` — has `index.html` at the root, or a `package.json` alongside a `vite.config.*`/`webpack.config.*`/`next.config.*`
9. `node` — has `package.json` (and didn't already match `web-frontend`)
10. `unknown` — none of the above matched

Report the determined type back to the calling skill/user in one line: `repo type: <type>` (plus the repo root path if it wasn't obvious from context).
