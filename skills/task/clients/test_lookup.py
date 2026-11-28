"""lookup.py: Treatise answers land as lookup, constraint and documentation nodes,
asking twice writes nothing new, and no engine records a reason and does not fail."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lookup  # noqa: E402
from _run import Graph  # noqa: E402
from atomicity import non_atomic_reason  # noqa: E402

HERE = Path(__file__).resolve().parent
STUBS = HERE / "fixtures" / "stubs"
sys.path.insert(0, str(HERE.parent / "taskgraph"))
import new_taskgraph  # noqa: E402

assert lookup.short("Prefer pathlib over os.path") == "Prefer pathlib over os.path"
assert lookup.short("Use small functions; keep them pure") == "Use small functions"
assert lookup.short("Do one thing. Then do another thing.") == "Do one thing"
assert lookup.short(";;") is None

tmp = Path(tempfile.mkdtemp(prefix="lookup-test-"))
path = tmp / "currGraph001.json"
new_taskgraph.scaffold(path, "001", "Add a verbose flag", "s", str(tmp), tmp)
g = str(path)

# no engine: recorded as asked-and-unavailable, and nothing else is written
old = os.environ["PATH"]
os.environ["PATH"] = "/nonexistent"
os.environ.pop("TREATISE_BIN", None)
try:
    lid = lookup.record_conventions(g, "src", str(tmp))
    n = Graph.load(g).nodes[lid]
    assert n.attrs["hits"] == "0" and "unavailable" in n.attrs["reason"], n.attrs
    assert not [x for x in Graph.load(g).nodes.values() if x.type == "constraint"]
    lid2, drifted, failed = lookup.record_recheck(g, str(tmp))
    assert (drifted, failed) == (0, 0) and "unavailable" in Graph.load(g).nodes[lid2].attrs["reason"]
    sk = lookup.record_skip(g, "conventions", "treatise not installed")
    assert Graph.load(g).nodes[sk].attrs["reason"] == "treatise not installed"
    assert lookup.record_skip(g, "conventions", "treatise not installed") == sk, "same skip, same node"
finally:
    os.environ["PATH"] = old

# with the stub: two axioms become constraints, each with its source in a documentation node
os.environ["TREATISE_BIN"] = str(STUBS / "treatise")
try:
    lid = lookup.record_conventions(g, "src", str(tmp))
    gr = Graph.load(g)
    n = gr.nodes[lid]
    assert n.attrs["source"] == "treatise" and n.attrs["scope"] == "src" and n.attrs["hits"] == "2", n.attrs
    cons = [x for x in gr.nodes.values() if x.type == "constraint"]
    docs = [x for x in gr.nodes.values() if x.type == "documentation"]
    assert len(cons) == 2 and len(docs) == 2
    for x in cons + docs:
        assert not non_atomic_reason(x.attrs["text"])
        assert gr.find_edges(lid, x.id, "yielded")
    assert all(d.attrs["source"].startswith("treatise:") for d in docs)
    before = len(gr.nodes), len(gr.edges)
    lookup.record_conventions(g, "src", str(tmp))
    g2 = Graph.load(g)
    assert (len(g2.nodes), len(g2.edges)) == before, "asking again adds nothing"

    # recheck: clean, then drifted
    lid, drifted, failed = lookup.record_recheck(g, str(tmp))
    assert drifted == 0 and failed == 0, (drifted, failed)
    os.environ["STUB_DRIFT"] = "1"
    lid, drifted, failed = lookup.record_recheck(g, str(tmp))
    assert drifted == 1 and failed == 1, (drifted, failed)
    assert Graph.load(g).nodes[lid].attrs["verify_failed"] == "1"
finally:
    os.environ.pop("TREATISE_BIN", None)
    os.environ.pop("STUB_DRIFT", None)

# the CLI
r = subprocess.run([sys.executable, str(HERE / "lookup.py"), "probe"], capture_output=True, text=True,
                   env={**os.environ, "PATH": "/nonexistent:/usr/bin:/bin", "TREATISE_BIN": ""})
assert r.returncode == 0 and "not installed" in r.stdout, r
r = subprocess.run([sys.executable, str(HERE / "lookup.py"), "recheck", g], capture_output=True, text=True,
                   env={**os.environ, "TREATISE_BIN": str(STUBS / "treatise")})
assert r.returncode == 0 and "drifted: 0" in r.stdout, r
print("ok")
