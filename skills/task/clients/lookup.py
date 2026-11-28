"""Ask Treatise, record what it said.

  lookup.py probe                                     is Treatise installed?
  lookup.py conventions <graph> --dir D [--repo R]    rules for a directory holding code
  lookup.py recheck <graph> [--repo R]                have any cited examples drifted?
  lookup.py skip <graph> --query conventions|recheck  record that Treatise was not asked

Each call records a `lookup` node, whether or not anything came back, so "asked and
found nothing" is different from "never asked". A missing or failing engine records
hits=0 with a reason; it never fails the run. Axioms become `constraint` nodes (with the
source kept in a `documentation` node) so later states can filter for them.
"""

import argparse
import re
import sys
from pathlib import Path

import _run
from _run import Graph, h, put, run_of
from atomicity import non_atomic_reason
from clients import engines


def short(text: str) -> str | None:
    """A treatise rule cut down to one atomic clause, or None if nothing usable remains."""
    text = re.sub(r"\s+", " ", text).strip()
    if not non_atomic_reason(text):
        return text
    first = re.split(r";| -- |—|(?<=[.!?])\s+(?=[A-Z])", text)[0].strip().rstrip(".")
    return first if first and not non_atomic_reason(first) else None


def record_conventions(graph_path: str, directory: str, repo: str | None = None) -> str:
    run = run_of(graph_path)
    repo = repo or run["repo"]
    path = str(Path(repo) / directory) if directory != "." else str(repo)
    project = Path(repo).name
    axioms = engines.treatise_axioms(path=path, project=project)
    found = engines.treatise_query(run["goal"], path=path, project=project) if run["goal"] else []
    entries = {e.id: e for e in (axioms or []) + (found or [])}
    lid = f"lookup:{h('treatise', 'conventions', sorted(entries), directory)}"
    attrs = {"source": "treatise", "query": "conventions", "scope": directory, "hits": str(len(entries)),
             "state": run["state"]}
    if axioms is None and found is None:
        attrs["reason"] = "treatise unavailable or unparseable"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", lid, **attrs)
        for e in entries.values():
            clause = short(e.text)
            if not clause:
                continue
            doc = f"doc-treatise-{e.id[:8]}"
            put(g, "documentation", doc, text=clause, source=f"treatise:{e.id}")
            g.add_edge(lid, doc, "yielded")
            if e.kind == "axiom":
                con = f"constraint-treatise-{e.id[:8]}"
                put(g, "constraint", con, text=clause)
                g.add_edge(lid, con, "yielded")
    return lid


def record_recheck(graph_path: str, repo: str | None = None) -> tuple:
    """(lookup id, drifted, verify_failed). Each recheck is its own node: the tree may have changed."""
    run = run_of(graph_path)
    rc = engines.treatise_recheck(repo or run["repo"])
    attrs = {"source": "treatise", "query": "recheck", "hits": str(rc.drifted if rc else 0),
             "verify_failed": str(rc.verify_failed if rc else 0), "state": run["state"]}
    if rc is None:
        attrs["reason"] = "treatise unavailable or unparseable"
    with Graph.locked(graph_path) as g:
        n = sum(1 for x in g.nodes.values() if x.type == "lookup" and x.attrs.get("query") == "recheck") + 1
        lid = f"lookup:recheck:{n}"
        put(g, "lookup", lid, **attrs)
    return lid, (rc.drifted if rc else 0), (rc.verify_failed if rc else 0)


def record_skip(graph_path: str, query: str, reason: str) -> str:
    run = run_of(graph_path)
    lid = f"lookup:{h('treatise', query, 'skipped')}"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", lid, source="treatise", query=query, hits="0", reason=reason, state=run["state"])
    return lid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    c = sub.add_parser("conventions")
    c.add_argument("graph")
    c.add_argument("--dir", required=True)
    c.add_argument("--repo")
    r = sub.add_parser("recheck")
    r.add_argument("graph")
    r.add_argument("--repo")
    s = sub.add_parser("skip")
    s.add_argument("graph")
    s.add_argument("--query", choices=["conventions", "recheck"], required=True)
    s.add_argument("--reason", default="treatise not installed")
    a = ap.parse_args()
    if a.cmd == "probe":
        path = engines.probe()["treatise"]
        print(f"treatise: installed ({path})" if path else "treatise: not installed")
    elif a.cmd == "conventions":
        print(record_conventions(a.graph, a.dir, a.repo))
    elif a.cmd == "recheck":
        lid, drifted, failed = record_recheck(a.graph, a.repo)
        print(f"{lid}\ndrifted: {drifted}\nverify_failed: {failed}")
    else:
        print(record_skip(a.graph, a.query, a.reason))


if __name__ == "__main__":
    main()
