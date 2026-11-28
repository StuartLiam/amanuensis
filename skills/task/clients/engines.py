"""Engine client (plan 8.4). Built inside amanuensis, tested against stubs
and captured Treatise/Atelier output; nothing here edits the Treatise or
Atelier repos — both are their own repos (~/Documents/Code/Treatise,
~/Documents/Code/Atelier), each at V1.

  Treatise prints text, not JSON. Parsers are written against the captured
  fixtures in fixtures/. If `treatise --help` ever lists --json this client
  should prefer it; until then parsing text is the contract.
  Atelier prints one JSON object per call (`next`, `widen`, `spark`, `mark`
  here); `next` and `widen` wrap their payload (`{"item":...}` and
  `{"candidates":[...]}`), unwrapped below. Atelier has no query-by-backlink,
  so `atelier_spark` cannot dedupe on its own — a caller wanting at-most-once
  semantics has to track backlinks itself (the way `_item` in atelier.py
  tracks the latest `next` instead of re-asking).

Every call returns None when the engine is absent, slow, fails, or prints
something unparseable. Nothing here raises.

Binary lookup: TREATISE_BIN / ATELIER_BIN, then PATH. TREATISE_DATA_DIR
becomes --data-dir.
"""

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field

TIMEOUT = 30


def probe() -> dict:
    out = {}
    for name in ("treatise", "atelier"):
        cand = os.environ.get(f"{name.upper()}_BIN") or shutil.which(name)
        out[name] = cand if cand and os.path.exists(cand) else None
    return out


def _run(name: str, args: list) -> str | None:
    """stdout of the engine call, or None if it is absent, slow, or failed."""
    binary = probe()[name]
    if binary is None:
        return None
    argv = [binary]
    if name == "treatise" and os.environ.get("TREATISE_DATA_DIR"):
        argv += ["--data-dir", os.environ["TREATISE_DATA_DIR"]]
    try:
        p = subprocess.run(argv + args, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 else None


# ---- Treatise --------------------------------------------------------------

@dataclass
class Entry:
    id: str
    scope: dict = field(default_factory=dict)
    text: str = ""
    note: str = ""
    kind: str = "axiom"


@dataclass
class Recheck:
    drifted: int
    lines: list = field(default_factory=list)

    @property
    def verify_failed(self) -> int:
        return sum(1 for x in self.lines if "verify" in x.lower())


_HEAD = re.compile(r"^([0-9a-f]{16})\s+\{(.*)\}\s*$")
_SUMMARY = re.compile(r"^\d+ axiom\(s\)")


def parse_entries(text: str) -> list | None:
    """Entries look like `<16 hex>  { k=v }`, then indented `text` and an
    optional `note: ...`. A trailing `N axiom(s)...` line is the summary.
    Returns None when no summary line is found (not Treatise output)."""
    entries, cur, summary = [], None, False
    for line in text.splitlines():
        if _SUMMARY.match(line):
            summary = True
            continue
        m = _HEAD.match(line)
        if m:
            scope = dict(kv.split("=", 1) for kv in m.group(2).split() if "=" in kv)
            cur = Entry(id=m.group(1), scope=scope)
            entries.append(cur)
        elif cur is not None and line.startswith("  "):
            body = line.strip()
            if body.startswith("note:"):
                cur.note = body[5:].strip()
            elif not cur.text:
                cur.text = body
                if not cur.scope and re.match(r"^\S+: ", body):
                    cur.kind = "pattern"
    return entries if summary else None


def _scope_args(path, project, lang) -> list:
    a = []
    if lang:
        a += ["--lang", lang]
    if project:
        a += ["--project", project]
    if path:
        a += ["--path", path]
    return a


def treatise_axioms(path=None, project=None, lang=None) -> list | None:
    out = _run("treatise", ["axioms", *_scope_args(path, project, lang)])
    return parse_entries(out) if out is not None else None


def treatise_query(text: str, path=None, project=None, lang=None, limit: int = 5) -> list | None:
    out = _run("treatise", ["query", text, *_scope_args(path, project, lang), "--limit", str(limit)])
    return parse_entries(out) if out is not None else None


def treatise_recheck(repo: str) -> Recheck | None:
    out = _run("treatise", ["recheck", "--repo", repo])
    if out is None:
        return None
    m = re.search(r"^(\d+) drifted ref\(s\)", out, re.M)
    if not m:
        return None
    rest = [ln for ln in out.splitlines() if ln.strip() and not re.match(r"^\d+ drifted ref", ln)]
    return Recheck(drifted=int(m.group(1)), lines=rest)


# ---- Atelier ---------------------------------------------------------------

def _json(name: str, args: list):
    out = _run(name, args)
    if out is None:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def atelier_next(repo: str) -> dict | None:
    """The next ready item: {"id","intent",...}, or None (also when the queue is empty)."""
    got = _json("atelier", ["next", "--repo", repo])
    item = got.get("item") if isinstance(got, dict) else None
    return item if isinstance(item, dict) and item.get("id") else None


def atelier_widen(seed: str, n: int = 4) -> list | None:
    got = _json("atelier", ["widen", "--seed", seed, "--n", str(n), "--no-model", "--no-embed"])
    candidates = got.get("candidates") if isinstance(got, dict) else None
    if not isinstance(candidates, list):
        return None
    out = []
    for c in candidates:
        if not isinstance(c, dict):
            continue
        payload = c.get("payload") if isinstance(c.get("payload"), dict) else {}
        out.append({"text": c.get("text", ""), "technique": payload.get("technique", "")})
    return out


def atelier_spark(intent: str, repo: str, backlink: str) -> str | None:
    """File a Spark. Atelier has no lookup-by-backlink, so this cannot dedupe on
    its own — see the module docstring."""
    got = _json("atelier", ["spark", intent, "--repo", repo, "--backlink", backlink])
    return got.get("id") if isinstance(got, dict) and got.get("id") else None


def atelier_mark(item: str, state: str, run: str) -> bool:
    """state: in_a_run or done. Setting the same state twice is a no-op."""
    return _run("atelier", ["mark", item, "--state", state, "--run", run]) is not None
