"""atelier.py end to end on the stub: next records the item, widen records options,
claim marks it once, and none of it repeats. Without Atelier every call records a reason
and a run goes on."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "taskgraph"))
import atelier  # noqa: E402
import new_taskgraph  # noqa: E402
from _run import Graph  # noqa: E402

STUBS = HERE / "fixtures" / "stubs"
tmp = Path(tempfile.mkdtemp(prefix="atelier-test-"))
path = tmp / "currGraph001.json"
new_taskgraph.scaffold(path, "001", "Add a verbose flag", "s", str(tmp), tmp)
g = str(path)


def lookups(**where):
    return [n for n in Graph.load(g).nodes.values() if n.type == "lookup"
            and all(n.attrs.get(k) == v for k, v in where.items())]


# without Atelier
old = os.environ["PATH"]
os.environ["PATH"] = "/nonexistent"
os.environ.pop("ATELIER_BIN", None)
try:
    assert atelier.record_next(g) is None
    assert lookups(query="next")[0].attrs["reason"] == "atelier unavailable"
    assert atelier.record_skip(g, "atelier not installed") == atelier.record_skip(g, "atelier not installed")
finally:
    os.environ["PATH"] = old

# with the stub
log = tmp / "calls.log"
os.environ.update(ATELIER_BIN=str(STUBS / "atelier"), STUB_LOG=str(log))
try:
    os.environ["STUB_EMPTY"] = "1"
    assert atelier.record_next(g) is None
    assert any(n.attrs.get("reason") == "no ready item" for n in lookups(query="next"))
    del os.environ["STUB_EMPTY"]

    got = atelier.record_next(g)
    assert got["id"] == "item-7"
    hit = [n for n in lookups(query="next") if n.attrs.get("item")]
    assert len(hit) == 1 and hit[0].attrs["intent"] == "Add a verbose flag to the cli" and hit[0].attrs["hits"] == "1"
    atelier.record_next(g)
    assert len([n for n in lookups(query="next") if n.attrs.get("item")]) == 1, "the same item is one node"

    opts = atelier.record_widen(g)
    assert len(opts) == 2
    gr = Graph.load(g)
    options = [n for n in gr.nodes.values() if n.type == "option"]
    assert len(options) == 2 and {o.attrs["technique"] for o in options} == {"inversion", "analogy"}
    atelier.record_widen(g)
    assert len([n for n in Graph.load(g).nodes.values() if n.type == "option"]) == 2

    assert atelier.record_claim(g) is True
    assert atelier.record_claim(g) is True
    marks = [c for c in log.read_text().splitlines() if c.startswith("mark ")]
    assert marks[0] == "mark item-7 --state in_a_run --run 001", marks
    assert len(lookups(query="claim")) == 1, "claiming twice is one record"
finally:
    for k in ("ATELIER_BIN", "STUB_LOG", "STUB_EMPTY"):
        os.environ.pop(k, None)

# widen and claim need an item first
tmp2 = Path(tempfile.mkdtemp(prefix="atelier-test-"))
p2 = tmp2 / "currGraph001.json"
new_taskgraph.scaffold(p2, "001", "x", "s", str(tmp2), tmp2)
for cmd in ("widen", "claim"):
    r = subprocess.run([sys.executable, str(HERE / "atelier.py"), cmd, str(p2)], capture_output=True, text=True)
    assert r.returncode != 0 and "atelier.py next" in r.stderr, r
print("ok")
