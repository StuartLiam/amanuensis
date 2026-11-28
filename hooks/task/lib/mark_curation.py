#!/usr/bin/env python3
"""Leave a failure marker in a run's graph when the curation chain fails or is skipped.

    mark_curation.py <graph> <task_id> <stage> [at]

stage is the chain stage that failed (drain, parser, curator, keeper) or the reason the
chain did not start (no_claude, no_transcript). at is the log offset the slice started at.
The marker is a `curation_failure` node with a belongs_to edge to the task node. Its id
carries stage and at, so the same failure at the same place is recorded once.
transition.py counts these nodes and says so when it shows a state.
Run by hooks and the chain, never by a model: the graph guard would deny it.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "task" / "fsm"))
from runtime import Graph  # noqa: E402


def main(graph: str, task_id: str, stage: str, at: str = "-") -> int:
    with Graph.locked(graph) as g:
        if task_id not in g.nodes:
            return 1
        nid = f"curation_failure:{task_id}:{stage}:{at}"
        if nid not in g.nodes:
            g.add_node(nid, "curation_failure", text=f"Graph curation failed at {stage}.", stage=stage, at=at)
            g.add_edge(nid, task_id, "belongs_to")
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit("usage: mark_curation.py <graph> <task_id> <stage> [at]")
    sys.exit(main(*sys.argv[1:]))
