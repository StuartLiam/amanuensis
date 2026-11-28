"""The /task runtime: moves a run through fsm/v3/state_machine_v3.jsonl.

A run is a task graph (currGraph<NNN>.json) whose task node carries `current_state`,
the id of a machine node. `advance()` is the only thing that changes it. Checked
before a move is written:

  - the transition exists (a machine edge from the current node to the target)
  - an edge with `requires_because` is given the id of a node that exists
  - a node with a `human` attr is left only after a hook recorded an answer to an
    AskUserQuestion asked during this visit (see `record_answer`)
  - a target that would be entered a third time (meta `max_visits`) goes to the
    blocked node the current node has an edge to, when it has one

An edge's `when` is text the agent judges. Nothing here evaluates it.

Visits are counted from the last reset. An `edited` move or a move out of a blocked node
starts a new pass after itself, and a `next_step` move starts one that includes itself
(the loop's next step is new work, not a retry of the last). A move whose edge is exempt
(cause `edited`, or a `when` starting "exempt from max_visits") is neither capped nor
counted. A `next_step` move is not capped, but it is counted.
"""

import sys
from pathlib import Path

FSM_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(FSM_DIR.parent / "lib"))
from _scriptorium_root import SCRIPTORIUM_ROOT  # noqa: E402

sys.path.insert(0, str(SCRIPTORIUM_ROOT / "lib" / "knowledge_graphs"))
from graph import Graph  # noqa: E402

import json  # noqa: E402

MACHINE_DIR = FSM_DIR / "v3"
MACHINE_FILE = MACHINE_DIR / "state_machine_v3.jsonl"
STATES_DIR = MACHINE_DIR / "states"
EXEMPT_CAUSES = {"edited"}
EXEMPT_WHEN = "exempt from max_visits"


class Refused(Exception):
    def __init__(self, msg: str, code: int = 1):
        super().__init__(msg)
        self.code = code


class Machine:
    def __init__(self, path: Path = MACHINE_FILE):
        self.meta, self.nodes, self.edges = {}, {}, []
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["kind"] == "meta":
                self.meta = r["attrs"]
            elif r["kind"] == "node":
                self.nodes[r["id"]] = r["attrs"]
            elif r["kind"] == "edge":
                self.edges.append((r["source"], r["target"], r["attrs"]))

    @property
    def max_visits(self) -> int:
        return int(self.meta.get("max_visits", "3"))

    def out(self, node_id: str) -> list:
        return [(t, a) for s, t, a in self.edges if s == node_id]

    def edge(self, src: str, dst: str):
        for t, a in self.out(src):
            if t == dst:
                return a
        return None

    def blocked_edge(self, src: str):
        """The edge from `src` to a blocked node that fires on the visit cap, or None."""
        for t, a in self.out(src):
            if self.nodes.get(t, {}).get("tag") == "blocked" and "max_visits" in a.get("when", ""):
                return t, a
        return None

    def instructions(self, node_id: str) -> str:
        f = STATES_DIR / f"{node_id}.md"
        if not f.exists():
            return ""
        return "\n".join(ln for ln in f.read_text().splitlines() if ln.strip() != "TODO").strip()


M = Machine()


def is_exempt(attrs: dict) -> bool:
    return attrs.get("cause") in EXEMPT_CAUSES or attrs.get("when", "").startswith(EXEMPT_WHEN)


def task_node(g: Graph):
    for n in g.nodes.values():
        if n.type == "task":
            return n
    return None


def moves(g: Graph) -> list:
    return sorted((n for n in g.nodes.values() if n.type == "move"), key=lambda n: int(n.attrs["seq"]))


def visits(g: Graph, state: str) -> int:
    """Counted entries into `state` since the last reset."""
    ms = moves(g)
    start = 0
    for i, m in enumerate(ms):
        if m.attrs.get("cause") == "next_step":
            start = i
        elif m.attrs.get("cause") == "edited" or m.attrs["from"].startswith("blocked@"):
            start = i + 1
    return sum(1 for m in ms[start:] if m.attrs["to"] == state and m.attrs.get("exempt") != "true")


def answered_here(g: Graph, state: str) -> bool:
    n = len(moves(g))
    return any(a.type == "answer" and a.attrs.get("state") == state and a.attrs.get("after_move") == str(n)
               for a in g.nodes.values())


def record_answer(graph_path: str, question: str, label: str) -> str:
    """Called by hooks/task/stamp_approval.sh, never by the model."""
    with Graph.locked(graph_path) as g:
        t = task_node(g)
        if t is None:
            raise Refused("graph has no task node")
        n = sum(1 for x in g.nodes.values() if x.type == "answer") + 1
        aid = f"answer:{t.id}:{n}"
        g.add_node(aid, "answer", state=t.attrs.get("current_state", ""), after_move=str(len(moves(g))),
                   question=question, label=label)
        return aid


def _write_move(g, tid, frm, to, cause, because=None, note=None, exempt=False) -> str:
    seq = len(moves(g)) + 1
    mid = f"move:{tid}:{seq}"
    attrs = {"from": frm, "to": to, "seq": str(seq), "cause": cause}
    if because:
        attrs["because"] = because
    if note:
        attrs["note"] = note
    if exempt:
        attrs["exempt"] = "true"
    g.add_node(mid, "move", **attrs)
    g.add_edge(mid, tid, "belongs_to")
    t = g.nodes[tid]
    t.attrs["current_state"] = to
    if M.nodes.get(to, {}).get("tag") == "repo_type":
        t.attrs["repo_type"] = to.removeprefix("repo_")
    return mid


def _legal(frm: str) -> str:
    rows = []
    for t, a in M.out(frm):
        bits = [a["when"]] if a.get("when") else []
        if a.get("requires_because") == "true":
            bits.append(f"reopens ({a.get('cause')}), needs --because <node id>")
        rows.append(f"  {t}" + (f"  [{'; '.join(bits)}]" if bits else ""))
    return "\n".join(rows) or "  nowhere (terminal)"


def describe(state: str, graph_path: str = "", task_id: str = "") -> str:
    node = M.nodes.get(state, {})
    lines = [f"state: {state} ({node.get('label', '')})"]
    if graph_path:
        lines.append(f"graph: {graph_path}  task: {task_id}")
    if node.get("skill"):
        lines.append(f"skill: {node['skill']}")
    if node.get("allowed_actions"):
        lines.append("tools: " + ", ".join(node["allowed_actions"]))
    if node.get("human"):
        lines.append(f"human: {node['human']} (ask with AskUserQuestion, then move on)")
    ins = M.instructions(state)
    if ins:
        lines.append("")
        lines.append(ins)
    lines.append("")
    lines.append("next:")
    lines.append(_legal(state))
    return "\n".join(lines)


def curation_note(g: Graph) -> str:
    """A line for the run when the curation chain failed or was skipped, else nothing."""
    n = sum(1 for x in g.nodes.values() if x.type == "curation_failure")
    return f"\n\ncuration: {n} failure(s) recorded in the graph (curation_failure nodes). The graph is missing what they cover." if n else ""


def show(graph_path: str) -> str:
    g = Graph.load(graph_path)
    t = task_node(g)
    if t is None:
        raise Refused("graph has no task node")
    return describe(t.attrs["current_state"], graph_path, t.id) + curation_note(g)


def advance(graph_path: str, task_id: str, to: str, because: str | None = None, note: str | None = None) -> tuple:
    """Returns (exit code, text). 0 moved, 3 moved to blocked instead. Raises Refused."""
    with Graph.locked(graph_path) as g:
        task = g.nodes.get(task_id)
        if task is None or task.type != "task":
            raise Refused(f"no such task node: {task_id!r}")
        frm = task.attrs.get("current_state", "")
        edge = M.edge(frm, to)
        if edge is None:
            raise Refused(f"no transition {frm!r} -> {to!r}. From {frm!r} you can go to:\n{_legal(frm)}")
        if M.nodes.get(frm, {}).get("human") and not answered_here(g, frm):
            raise Refused(f"{frm} is a human state: ask the user with AskUserQuestion and wait for the answer before moving on.")
        if edge.get("requires_because") == "true" and (not because or because not in g.nodes):
            raise Refused(f"reopening {to} ({edge.get('cause')}) needs --because <an existing node id> naming what justifies it.")
        exempt = is_exempt(edge)
        if not exempt and edge.get("cause") != "next_step" and M.nodes.get(to, {}).get("tag") != "blocked":
            n = visits(g, to) + 1
            blocked = M.blocked_edge(frm) if n >= M.max_visits else None
            if blocked:
                b, _ = blocked
                _write_move(g, task_id, frm, b, "blocked", because, f"{to} would be visit {n} (cap {M.max_visits})")
                return 3, (f"blocked: {to} would be visit {n} (cap {M.max_visits}). Now in {b}.\n\n" + describe(b, graph_path, task_id) + curation_note(g))
        _write_move(g, task_id, frm, to, edge.get("cause", "forward"), because, note, exempt)
    return 0, f"moved: {frm} -> {to}\n\n" + describe(to, graph_path, task_id) + curation_note(g)


def is_finished(t) -> bool:
    """The run reached `end` or an abandoned state. Same set hooks/task/active_run.sh skips."""
    s = t.attrs.get("current_state", "")
    return s == "end" or s == "abandoned" or s.startswith("abandoned@")


def find_run(session_id: str) -> tuple:
    """(graph path, task id) of the newest live run for a session, the same lookup
    hooks/task/active_run.sh does. A finished run does not count. Raises Refused when there is none."""
    best = None
    for f in (SCRIPTORIUM_ROOT / "Lectern").glob("*/tasks/graphs/currGraph*.json"):
        t = task_node(Graph.load(str(f)))
        if t is not None and t.attrs.get("session_id") == session_id and not is_finished(t):
            if best is None or f.stat().st_mtime > best[0].stat().st_mtime:
                best = (f, t.id)
    if best is None:
        raise Refused(f"no live /task run for session {session_id!r}")
    return str(best[0]), best[1]
