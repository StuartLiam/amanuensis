"""Self-check: next_id is monotonic even after its graphs_dir is emptied out
(what Reviewing's archive step does to every finished run), and two callers
racing on an empty counter file still get distinct ids. Also: --repo, when
passed, is honored verbatim rather than re-derived from git/cwd, and the
task node written to the graph carries session_id/repo as attrs (what
hooks/task/active_run.sh reads back, with no currSteps file to source them
from)."""

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
from new_taskgraph import next_id  # noqa: E402

SCRIPTORIUM_ROOT = Path(os.environ.get("SCRIPTORIUM_ROOT", Path.home() / "Documents/Code/scriptorium"))
sys.path.insert(0, str(SCRIPTORIUM_ROOT / "lib" / "knowledge_graphs"))
from graph import Graph  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    graphs_dir = Path(tmp) / "graphs"
    graphs_dir.mkdir()
    counter_file = Path(tmp) / ".next_id"

    assert next_id(counter_file, graphs_dir) == "001"
    assert next_id(counter_file, graphs_dir) == "002"

    # Simulate Reviewing archiving every run out of graphs_dir -- next_id must
    # not fall back to counting the now-empty directory.
    assert next_id(counter_file, graphs_dir) == "003"

with tempfile.TemporaryDirectory() as tmp:
    graphs_dir = Path(tmp) / "graphs"
    graphs_dir.mkdir()
    counter_file = Path(tmp) / ".next_id"

    results = []
    threads = [threading.Thread(target=lambda: results.append(next_id(counter_file, graphs_dir))) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == [f"{i:03d}" for i in range(1, 21)], results

with tempfile.TemporaryDirectory() as tmp:
    # main() always cwd's into scriptorium's real lib/knowledge_graphs/ to
    # call create.py now (plugin root resolves via new_taskgraph.py's own
    # __file__, not graphs_dir's location), so graphs_dir itself can be any
    # bare tmp dir. The counter file still has to be isolated too, via the
    # env override -- otherwise this would increment the real, global run-id
    # counter.
    graphs_dir = Path(tmp) / "graphs"
    graphs_dir.mkdir()
    counter_file = Path(tmp) / ".next_id"

    subprocess.run(
        [sys.executable, str(Path(__file__).parent / "new_taskgraph.py"), str(graphs_dir),
         "--session-id", "test-session", "--title", "test", "--repo", "/explicit/repo/root"],
        check=True, capture_output=True, text=True,
        env={**os.environ, "AMANUENSIS_TASK_COUNTER": str(counter_file)},
    )
    written = Graph.load(str(graphs_dir / "currGraph001.json"))
    task = written.nodes["001"]
    assert task.type == "task", task.type
    assert task.attrs["repo"] == "/explicit/repo/root", task.attrs
    assert task.attrs["session_id"] == "test-session", task.attrs
    assert task.attrs["title"] == "test", task.attrs
    assert task.attrs["current_state"] == "start" and task.attrs["machine_version"] == "3", task.attrs

with tempfile.TemporaryDirectory() as tmp:
    # task node in start, origin.
    graphs_dir = Path(tmp) / "tasks" / "graphs"
    graphs_dir.mkdir(parents=True)
    counter_file = Path(tmp) / ".next_id"
    env = {**os.environ, "AMANUENSIS_TASK_COUNTER": str(counter_file)}
    subprocess.run(
        [sys.executable, str(Path(__file__).parent / "new_taskgraph.py"), str(graphs_dir),
         "--session-id", "s2", "--title", "Do it. Then do more.", "--repo", "/r"],
        check=True, capture_output=True, text=True, env=env)
    g2 = Graph.load(str(graphs_dir / "currGraph001.json"))
    t2 = g2.nodes["001"]
    assert t2.attrs["machine_version"] == "3" and t2.attrs["current_state"] == "start", t2.attrs
    assert not [n for n in g2.nodes.values() if n.type == "move"], "a new run has made no move yet"
    origins = [n for n in g2.nodes.values() if n.type == "origin"]
    assert len(origins) == 1 and origins[0].attrs["text"] == "Do it. Then do more.", origins
    assert g2.find_edges(source=origins[0].id, target="001", type="originates")

print("ok")
