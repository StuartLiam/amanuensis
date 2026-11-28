"""The v3 machine file is well formed: every node and edge follows the primitives, every
state can be reached and can end, every state has its instructions, and the vocabulary
(cause, human, allowed_actions) is declared. Run: python3 test_machine_v3.py"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime  # noqa: E402

V3 = runtime.MACHINE_DIR
recs = [json.loads(line) for line in runtime.MACHINE_FILE.read_text().splitlines() if line.strip()]
prim = [json.loads(line) for line in (V3 / "state_machine_v3_primitives.jsonl").read_text().splitlines() if line.strip()]

meta = next(r for r in recs if r["kind"] == "meta")["attrs"]
assert meta["version"] == "3" and meta["max_visits"] == "3", meta
nodes = {r["id"]: r["attrs"] for r in recs if r["kind"] == "node"}
edges = [(r["source"], r["target"], r["attrs"]) for r in recs if r["kind"] == "edge"]
assert len(nodes) == len([r for r in recs if r["kind"] == "node"]), "duplicate node id"
pairs = [(s, t) for s, t, _ in edges]
assert len(pairs) == len(set(pairs)), "duplicate edge"
assert all(s in nodes and t in nodes for s, t in pairs), "dangling edge"

ntype = next(r for r in prim if r["kind"] == "node_type")["attrs"]
etype = next(r for r in prim if r["kind"] == "edge_type")["attrs"]
enum = {r["name"]: {v["value"] for v in r["values"]} for r in prim if r["kind"] == "enum"}
for i, a in nodes.items():
    assert all(k in a for k in ntype["required_attrs"]), (i, "missing required attr")
    assert set(a) <= set(ntype["required_attrs"] + ntype["optional_attrs"]), (i, "unknown attr")
    assert all(x in enum["allowed_actions"] for x in a.get("allowed_actions", [])), (i, "undeclared action")
    if "human" in a:
        assert a["human"] in enum["human"], (i, a["human"])
for s, t, a in edges:
    assert all(k in a for k in etype["required_attrs"]), (s, t, "missing required attr")
    assert set(a) <= set(etype["required_attrs"] + etype["optional_attrs"]), (s, t, "unknown attr")
    assert a["criteria_kind"] in enum["criteria_kind"], (s, t)
    if "cause" in a:
        assert a["cause"] in enum["cause"], (s, t, a["cause"])
    if a.get("requires_because") == "true":
        assert "cause" in a, (s, t, "reopen without a cause")
    if a.get("cause") in {"not_trivial", "not_simple", "not_complex", "wrong_goal", "bad_plan", "failed_check", "edited", "unbuilt"}:
        assert a.get("requires_because") == "true", (s, t, "a reopen must require --because")

# every state can be reached from start, and every state reaches a terminal
adj = {}
for s, t in pairs:
    adj.setdefault(s, []).append(t)


def reach(a):
    seen, todo = {a}, [a]
    while todo:
        for t in adj.get(todo.pop(), []):
            if t not in seen:
                seen.add(t)
                todo.append(t)
    return seen


assert set(nodes) <= reach("start"), sorted(set(nodes) - reach("start"))
terminals = {i for i in nodes if not adj.get(i)}
assert terminals == {"end", "abandoned"} | {i for i in nodes if i.startswith("abandoned@")}, terminals
assert all(reach(i) & terminals for i in nodes), [i for i in nodes if not reach(i) & terminals]

# a state with a human attr, other than a terminal, can ask
for i, a in nodes.items():
    if "human" in a and i not in terminals:
        assert "AskUserQuestion" in a["allowed_actions"], i

# only the states that make changes may edit
EDITORS = re.compile(r"^(trivial_do|(simple|complex)_exec_step|(trivial|simple|complex)_(docs|lint))$")
for i, a in nodes.items():
    can_edit = bool({"Edit", "Write"} & set(a.get("allowed_actions", [])))
    assert can_edit == bool(EDITORS.match(i)), (i, "edit access")

# a cap edge lands on a blocked node, and a blocked node has a way out
for s, t, a in edges:
    if "max_visits" in a.get("when", "") and not runtime.is_exempt(a):
        assert nodes[t]["tag"] == "blocked", (s, t)
for i, a in nodes.items():
    if a["tag"] == "blocked":
        assert len(adj[i]) == 2, i

# every state has instructions, and no file is left over
files = {f.stem for f in (V3 / "states").glob("*.md") if f.name != "README.md"}
assert files == set(nodes), (sorted(files ^ set(nodes)))
for i in nodes:
    assert runtime.M.instructions(i), (i, "empty instructions")

print("ok")
