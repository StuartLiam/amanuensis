"""Scaffold a brand-new /task run's task graph: create currGraph<NNN>.json
holding the task node (in `start`) and the origin node.

Writes the graph directly (like knowledge_graphs/create.py and
index/index_repo.py do for their own stores) rather than through Claude's
Edit/Write tool.

The task node's session_id/repo attrs are what let hooks/task/active_run.sh
resolve "which task graph belongs to this session" with no separate
currSteps file to read them from.

The task node's position is a node id of fsm/v3/state_machine_v3.jsonl, starting at
`start`. hooks/task/allowed_actions_guard.sh reads it on every tool call, and
skills/task/fsm/transition.py is the only sanctioned way to advance it.
"""

import argparse
import fcntl
import hashlib
import os
import subprocess
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from _scriptorium_root import SCRIPTORIUM_ROOT  # noqa: E402

sys.path.insert(0, str(SCRIPTORIUM_ROOT / "lib" / "knowledge_graphs"))
from graph import Graph  # noqa: E402


def next_id(counter_file: Path, graphs_dir: Path) -> str:
    """Monotonic across the plugin's lifetime, not a count of what's currently
    in graphs_dir -- land archives (moves out) each run's file as soon as
    it completes, so a live count resets and reissues ids finished runs
    already used. Backed by a counter file, flock-guarded so two `/task`
    runs starting at the same moment can't race onto the same id. counter_file
    is always one fixed location under this plugin, never derived from
    graphs_dir -- graphs_dir can now be any repo's own Lectern folder, and
    per-repo counters would silently reopen the exact collision this function
    already exists to avoid."""
    counter_file.touch(exist_ok=True)
    with open(counter_file, "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        raw = f.read().strip()
        n = int(raw) if raw else max(
            (int(p.stem.removeprefix("currGraph")) for p in graphs_dir.glob("currGraph*.json")),
            default=0,
        )
        n += 1
        f.seek(0)
        f.truncate()
        f.write(str(n))
    return f"{n:03d}"


def scaffold(task_graph_file: Path, nnn: str, title: str, session_id: str, repo: str, graphs_dir: Path) -> None:
    """The task node, in `start`, and the origin node with its originates edge."""
    with Graph.locked(str(task_graph_file)) as g:
        g.add_node(nnn, "task", title=title, session_id=session_id, repo=repo,
                   current_state="start", machine_version="3")
        origin_id = f"origin:{hashlib.sha1(title.encode()).hexdigest()[:12]}"
        g.add_node(origin_id, "origin", text=title, source="user")
        g.add_edge(origin_id, nnn, "originates")
    print(f"wrote {task_graph_file} (id {nnn}), task node in start, {origin_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("graphs_dir", help="e.g. <scriptorium>/Lectern/<project>/tasks/graphs")
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--title", required=True,
                         help="this run's task node title -- the raw request is fine; refine it later "
                              "with knowledge_graphs/update.py once frame restates the goal")
    parser.add_argument("--repo", help="defaults to `git rev-parse --show-toplevel`, then cwd")
    args = parser.parse_args()

    repo = args.repo
    if not repo:
        try:
            repo = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
            ).stdout.strip()
        except (subprocess.CalledProcessError, FileNotFoundError):
            repo = str(Path.cwd())

    graphs_dir = Path(args.graphs_dir).resolve()
    graphs_dir.mkdir(parents=True, exist_ok=True)
    # AMANUENSIS_TASK_COUNTER override exists for test isolation (see
    # test_new_taskgraph.py) -- production always uses the fixed default.
    counter_file = Path(os.environ.get(
        "AMANUENSIS_TASK_COUNTER", str(PLUGIN_ROOT / "assets" / "tasks" / ".next_id")
    ))
    nnn = next_id(counter_file, graphs_dir)

    task_graph_file = graphs_dir / f"currGraph{nnn}.json"
    scaffold(task_graph_file, nnn, args.title, args.session_id, repo, graphs_dir)


if __name__ == "__main__":
    main()
