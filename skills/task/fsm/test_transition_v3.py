"""Walks through the v3 machine on a scratch run: happy paths, refusals, the human gate,
the visit cap and its resets. Run: python3 test_transition_v3.py"""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import runtime  # noqa: E402
from runtime import Graph, Refused, advance, record_answer  # noqa: E402

sys.path.insert(0, str(HERE.parent / "taskgraph"))
import new_taskgraph  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="transition-test-"))
N = [0]


def new_run():
    N[0] += 1
    graphs = TMP / f"g{N[0]}"
    graphs.mkdir()
    nnn = f"{N[0]:03d}"
    path = graphs / f"currGraph{nnn}.json"
    new_taskgraph.scaffold(path, nnn, "test", "s", "/r", graphs)
    return str(path), nnn


def state(path):
    g = Graph.load(path)
    return runtime.task_node(g).attrs["current_state"]


def go(path, tid, *states, because="origin"):
    """Advance along `states`, answering a human state before leaving it."""
    last = None
    for s in states:
        cur = state(path)
        if runtime.M.nodes[cur].get("human"):
            record_answer(path, "q", "a")
        b = None
        if runtime.M.edge(cur, s) and runtime.M.edge(cur, s).get("requires_because") == "true":
            b = because if because != "origin" else next(n for n in Graph.load(path).nodes if n.startswith("origin:"))
        last = advance(path, tid, s, b)
    return last


def refused(fn, *a, **kw):
    try:
        fn(*a, **kw)
    except Refused as e:
        return str(e)
    raise AssertionError("expected a refusal")


TO_CLASS = ["determine_repo_type", "repo_python", "classify"]
TO_TRIVIAL_DO = TO_CLASS + ["class_0", "trivial_frame", "trivial_look", "trivial_baseline", "trivial_do"]
TO_SIMPLE_PLAN = TO_CLASS + ["class_1", "simple_frame", "simple_treatise_probe", "simple_treatise_skip",
                             "simple_treatise_done", "simple_look", "simple_baseline", "simple_exec_plan"]

# --- a trivial run, start to end, and the repo type lands on the task node
p, t = new_run()
go(p, t, *TO_TRIVIAL_DO, "trivial_check", "trivial_scope", "trivial_docs", "trivial_lint", "trivial_report",
   "trivial_ask_accept", "end@trivial", "end")
assert state(p) == "end"
assert runtime.task_node(Graph.load(p)).attrs["repo_type"] == "python"
assert refused(advance, p, t, "start").startswith("no transition 'end' -> 'start'")

# --- a move with no edge is refused, and says where to go
p, t = new_run()
msg = refused(advance, p, t, "end")
assert "determine_repo_type" in msg and state(p) == "start", msg

# --- the human gate: no answer, no exit; an answer opens it once
go(p, t, *TO_CLASS, "class_0", "trivial_frame", "trivial_look", "trivial_baseline", "trivial_do", "trivial_check",
   "trivial_scope", "trivial_docs", "trivial_lint", "trivial_report", "trivial_ask_accept")
assert "human state" in refused(advance, p, t, "end@trivial")
record_answer(p, "Accept?", "Accept")
code, text = advance(p, t, "end@trivial")
assert code == 0 and "moved: trivial_ask_accept -> end@trivial" in text

# --- an answer given in an earlier visit does not open a later one
p, t = new_run()
go(p, t, *TO_TRIVIAL_DO, "trivial_check", "trivial_scope", "trivial_docs", "trivial_lint", "trivial_report", "trivial_ask_accept")
record_answer(p, "Accept?", "Reject")
origin = next(n for n in Graph.load(p).nodes if n.startswith("origin:"))
advance(p, t, "trivial_frame", because=origin)
go(p, t, "trivial_look", "trivial_report", "trivial_ask_accept")
assert "human state" in refused(advance, p, t, "end@trivial")

# --- a reopen needs --because naming a real node
p, t = new_run()
go(p, t, *TO_TRIVIAL_DO, "trivial_check")
assert "--because" in refused(advance, p, t, "trivial_do")
assert "--because" in refused(advance, p, t, "trivial_do", because="no-such-node")
assert advance(p, t, "trivial_do", because=next(n for n in Graph.load(p).nodes if n.startswith("move:")))[0] == 0

# --- the third entry into a state goes to blocked, an unblock starts a new pass
p, t = new_run()
go(p, t, *TO_TRIVIAL_DO, "trivial_check", "trivial_do", "trivial_check")
code, text = advance(p, t, "trivial_do", because=next(n for n in Graph.load(p).nodes if n.startswith("move:")))
assert code == 3 and state(p) == "blocked@trivial" and "visit 3" in text, (code, text)
go(p, t, "trivial_frame", "trivial_look", "trivial_baseline")
code, _ = advance(p, t, "trivial_do")
assert code == 0 and state(p) == "trivial_do"

# --- an edit sends the run back to the check without counting, however many times
p, t = new_run()
go(p, t, *TO_TRIVIAL_DO, "trivial_check", "trivial_scope", "trivial_docs", "trivial_check", "trivial_scope",
   "trivial_docs", "trivial_lint", "trivial_check", "trivial_scope", "trivial_docs", "trivial_lint", "trivial_report")
assert state(p) == "trivial_report", state(p)

# --- a class with no branch stops at unbuilt and can be given up
p, t = new_run()
go(p, t, *TO_CLASS, "class_2", "unbuilt", "abandoned")
assert state(p) == "abandoned"

# --- the execution loop: each step is its own visit, a step that keeps failing is not
p, t = new_run()
go(p, t, *TO_SIMPLE_PLAN, "simple_ask_plan", "simple_exec_step", "simple_exec_verify", "simple_exec_next",
   "simple_exec_step", "simple_exec_verify", "simple_exec_next", "simple_exec_step", "simple_exec_verify",
   "simple_exec_next", "simple_exec_step", "simple_exec_verify", "simple_exec_next", "simple_exec_done")
assert state(p) == "simple_exec_done"

p, t = new_run()
go(p, t, *TO_SIMPLE_PLAN, "simple_ask_plan", "simple_exec_step", "simple_exec_verify", "simple_exec_next",
   "simple_exec_step", "simple_exec_verify")
because = next(n for n in Graph.load(p).nodes if n.startswith("move:"))
assert advance(p, t, "simple_exec_step", because=because)[0] == 0
go(p, t, "simple_exec_verify")
code, text = advance(p, t, "simple_exec_step", because=because)
assert code == 3 and state(p) == "blocked@simple", (code, text)

# --- show prints the current state, its instructions and the way on
out = runtime.show(p)
assert "state: blocked@simple" in out and "next:" in out and "simple_frame" in out, out

# --- the CLI: a refusal exits 1 with the message on stderr, a move exits 0
p, t = new_run()
cli = [sys.executable, str(HERE / "transition.py"), "--graph", p, "--task", t]
r = subprocess.run(cli + ["end"], capture_output=True, text=True)
assert r.returncode == 1 and "no transition" in r.stderr, r
r = subprocess.run(cli + ["determine_repo_type"], capture_output=True, text=True)
assert r.returncode == 0 and "moved: start -> determine_repo_type" in r.stdout and "M-determine-repo-type" in r.stdout, r
r = subprocess.run(cli + ["--show"], capture_output=True, text=True)
assert r.returncode == 0 and "state: determine_repo_type" in r.stdout, r
r = subprocess.run([sys.executable, str(HERE / "transition.py"), "--session", "no-such-session", "--show"], capture_output=True, text=True)
assert r.returncode == 1 and "no live /task run" in r.stderr, r

print("ok")
