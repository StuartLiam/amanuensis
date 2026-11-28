"""Ask Atelier, record what it said.

  atelier.py probe                          is Atelier installed?
  atelier.py next <graph> [--repo R]        the next ready item
  atelier.py widen <graph>                  design options seeded from that item's intent
  atelier.py claim <graph>                  mark that item in_a_run
  atelier.py skip <graph> [--reason ...]    record that Atelier was not asked

Each call records a `lookup` node, whether or not anything came back. A missing or
failing engine records hits=0 with a reason; it never fails the run. `widen` and `claim`
act on the item the latest `next` found.
"""

import argparse
import sys

import _run
from _run import Graph, h, put, run_of
from clients import engines


def _item(g) -> dict | None:
    """The latest `next` lookup that found an item."""
    found = [n for n in g.nodes.values() if n.type == "lookup" and n.attrs.get("source") == "atelier"
             and n.attrs.get("query") == "next" and n.attrs.get("item")]
    return found[-1].attrs if found else None


def record_next(graph_path: str, repo: str | None = None) -> dict | None:
    run = run_of(graph_path)
    got = engines.atelier_next(repo or run["repo"])
    attrs = {"source": "atelier", "query": "next", "hits": "1" if got else "0", "state": run["state"]}
    if got:
        attrs.update(item=got["id"], intent=got.get("intent", ""))
    elif engines.probe()["atelier"] is None:
        attrs["reason"] = "atelier unavailable"
    else:
        attrs["reason"] = "no ready item"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", f"lookup:{h('atelier', 'next', got and got['id'] or attrs['reason'])}", **attrs)
    return got


def record_widen(graph_path: str) -> list | None:
    run = run_of(graph_path)
    item = _item(Graph.load(graph_path))
    if not item:
        sys.exit("no Atelier item yet: run `atelier.py next` first")
    opts = engines.atelier_widen(item["intent"])
    attrs = {"source": "atelier", "query": "widen", "item": item["item"], "hits": str(len(opts or [])),
             "state": run["state"]}
    if opts is None:
        attrs["reason"] = "atelier unavailable or unparseable"
    lid = f"lookup:{h('atelier', 'widen', item['item'], opts)}"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", lid, **attrs)
        for o in opts or []:
            oid = f"option:{h(item['item'], o)}"
            put(g, "option", oid, text=o.get("text", "") if isinstance(o, dict) else str(o),
                technique=o.get("technique", "") if isinstance(o, dict) else "")
            g.add_edge(lid, oid, "yielded")
    return opts


def record_claim(graph_path: str) -> bool:
    run = run_of(graph_path)
    item = _item(Graph.load(graph_path))
    if not item:
        sys.exit("no Atelier item yet: run `atelier.py next` first")
    ok = engines.atelier_mark(item["item"], "in_a_run", run["task"])
    attrs = {"source": "atelier", "query": "claim", "item": item["item"], "hits": "1" if ok else "0",
             "state": run["state"]}
    if not ok:
        attrs["reason"] = "atelier unavailable or refused the mark"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", f"lookup:{h('atelier', 'claim', item['item'], ok)}", **attrs)
    return ok


def record_skip(graph_path: str, reason: str) -> str:
    run = run_of(graph_path)
    lid = f"lookup:{h('atelier', 'skipped', reason)}"
    with Graph.locked(graph_path) as g:
        put(g, "lookup", lid, source="atelier", query="skipped", hits="0", reason=reason, state=run["state"])
    return lid


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    n = sub.add_parser("next")
    n.add_argument("graph")
    n.add_argument("--repo")
    for name in ("widen", "claim"):
        sub.add_parser(name).add_argument("graph")
    s = sub.add_parser("skip")
    s.add_argument("graph")
    s.add_argument("--reason", default="atelier not installed")
    a = ap.parse_args()
    if a.cmd == "probe":
        path = engines.probe()["atelier"]
        print(f"atelier: installed ({path})" if path else "atelier: not installed")
    elif a.cmd == "next":
        got = record_next(a.graph, a.repo)
        print(f"item: {got['id']}\nintent: {got.get('intent', '')}" if got else "no ready item")
    elif a.cmd == "widen":
        opts = record_widen(a.graph)
        for o in opts or []:
            print(f"- {o.get('technique', '')}: {o.get('text', '')}" if isinstance(o, dict) else f"- {o}")
        if not opts:
            print("no options")
    elif a.cmd == "claim":
        print("claimed" if record_claim(a.graph) else "not claimed")
    else:
        print(record_skip(a.graph, a.reason))


if __name__ == "__main__":
    main()
