"""Shared by lookup.py and atelier.py: reading the run's task graph and writing the
nodes an engine call leaves in it. Every node id is content-addressed, so asking twice
writes nothing new."""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fsm"))
import runtime  # noqa: E402,F401
from runtime import Graph  # noqa: E402,F401


def h(*parts) -> str:
    return hashlib.sha1("\x00".join(str(p) for p in parts).encode()).hexdigest()[:12]


def run_of(graph_path: str) -> dict:
    """The run's task id, repo, current state and the origin's words (the user's request)."""
    g = Graph.load(graph_path)
    t = runtime.task_node(g)
    if t is None:
        sys.exit(f"{graph_path} has no task node")
    origin = next((n.attrs.get("text", "") for n in g.nodes.values() if n.type == "origin"), t.attrs.get("title", ""))
    return {"task": t.id, "repo": t.attrs.get("repo", "."), "state": t.attrs.get("current_state", ""), "goal": origin}


def put(g, type: str, id: str, **attrs) -> bool:
    """Add a node once. True when it was new. A lookup belongs to the run's task node."""
    if id in g.nodes:
        return False
    g.add_node(id, type, **attrs)
    if type == "lookup":
        g.add_edge(id, runtime.task_node(g).id, "belongs_to")
    return True
