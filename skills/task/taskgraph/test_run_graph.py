"""A run graph is useful when a reader can follow it from the task node to everything the run did.

`check_run_graph` states that as rules and returns what breaks them. The test builds a real
run (scaffold, moves, engine lookups, curated nodes) and checks it passes, feeds the checker a
broken graph to check it notices, then checks the parts that keep the graph that way: the guard
that lets only the curation chain write it, the curation chain's cursor and failure marker, and
the lookup of a session's live run.

Runs under a scratch SCRIPTORIUM_ROOT, so nothing here touches the real Lectern. The stub
`claude` stands in for the three headless agents; the real scriptorium graph code is linked in.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
REAL_SCRIPTORIUM = Path(os.environ.get("SCRIPTORIUM_ROOT", Path.home() / "Documents/Code/scriptorium"))

ROOT = Path(tempfile.mkdtemp(prefix="run-graph-test-"))
GRAPHS = ROOT / "Lectern" / "proj" / "tasks" / "graphs"
GRAPHS.mkdir(parents=True)
(ROOT / "Persistent" / "knowledge_graphs").mkdir(parents=True)
(ROOT / "lib").symlink_to(REAL_SCRIPTORIUM / "lib")
KG = ROOT / "lib" / "knowledge_graphs"
os.environ["SCRIPTORIUM_ROOT"] = str(ROOT)
os.environ["CLAUDE_PLUGIN_ROOT"] = str(PLUGIN)
os.environ.pop("AMANUENSIS_KEEPER", None)

sys.path.insert(0, str(PLUGIN / "skills" / "task" / "fsm"))
sys.path.insert(0, str(PLUGIN / "skills" / "task" / "taskgraph"))
sys.path.insert(0, str(KG))
import new_taskgraph  # noqa: E402
import runtime  # noqa: E402
from atomicity import non_atomic_reason  # noqa: E402
from runtime import Graph  # noqa: E402

SESSION = "rg-session"
CLIENTS = PLUGIN / "skills" / "task" / "clients"
HOOKS = PLUGIN / "hooks"
CURATED = {"idea", "documentation", "constraint", "question", "option"}


def check_run_graph(g) -> list:
    """What is wrong with this run graph, one string each. Empty means it is useful:
    one task, one origin that originates it, every move and lookup belongs to the task,
    every curated node states one atomic fact, and nothing is cut off from the task.
    ponytail: `answer` nodes are left out of the connectivity rule. Nothing links them to
    the task yet. Upgrade path: link them in runtime.record_answer and drop the exception."""
    task = runtime.task_node(g)
    if task is None:
        return ["no task node"]
    out = []
    has = lambda s, t, k: any(e.source == s and e.target == t and e.type == k for e in g.edges)  # noqa: E731
    origins = [n for n in g.nodes.values() if n.type == "origin"]
    if len(origins) != 1 or not has(origins[0].id, task.id, "originates"):
        out.append("the task needs exactly one origin with an originates edge")
    for n in g.nodes.values():
        if n.type in ("move", "lookup") and not has(n.id, task.id, "belongs_to"):
            out.append(f"{n.id} does not belong to the task")
        if n.type in CURATED or n.type == "curation_failure":
            why = non_atomic_reason(n.attrs.get("text", ""))
            if why:
                out.append(f"{n.id} is not atomic: {why}")
            if n.type == "documentation" and not n.attrs.get("source"):
                out.append(f"{n.id} is documentation with no source")
    seen, todo = {task.id}, [task.id]
    while todo:
        cur = todo.pop()
        for e in g.edges:
            for a, b in ((e.source, e.target), (e.target, e.source)):
                if a == cur and b not in seen:
                    seen.add(b)
                    todo.append(b)
    out += [f"{n.id} is not connected to the task" for n in g.nodes.values() if n.id not in seen and n.type != "answer"]
    return out


def sh(argv, env=None, **kw):
    return subprocess.run([str(a) for a in argv], capture_output=True, text=True, env={**os.environ, **(env or {})}, **kw)


def new_run(name="currGraph001.json", session=SESSION):
    path = GRAPHS / name
    new_taskgraph.scaffold(path, name[9:12], "fix it", session, "/r", GRAPHS)
    return path


def state(path, s):
    with Graph.locked(str(path)) as g:
        runtime.task_node(g).attrs["current_state"] = s


# ------------------------------------------------------------------ a real run passes the check
G = new_run()
for s in ("determine_repo_type", "repo_python", "classify", "class_3", "complex_atelier_probe", "complex_atelier_skip"):
    runtime.advance(str(G), "001", s)
assert sh([sys.executable, CLIENTS / "atelier.py", "skip", G]).returncode == 0
assert sh([sys.executable, CLIENTS / "lookup.py", "skip", G, "--query", "conventions"]).returncode == 0
g = Graph.load(str(G))
assert sum(1 for n in g.nodes.values() if n.type == "move") == 6 and sum(1 for n in g.nodes.values() if n.type == "lookup") == 2
assert check_run_graph(g) == [], check_run_graph(g)

# The keeper's writes: an atomic node is created and linked in one call, a bundled one is refused.
def create(*a):
    return sh([sys.executable, "create.py", *a], cwd=KG)


ok = create("node", G, "idea:1", "--type", "idea", "--attr", "text=The check runs once before any edit.", "--belongs-to", "001")
assert ok.returncode == 0, ok.stderr
bad = create("node", G, "idea:2", "--type", "idea", "--attr", "text=It runs once; it also fails twice.", "--belongs-to", "001")
assert bad.returncode != 0 and "not atomic" in bad.stderr and "idea:2" not in Graph.load(str(G)).nodes
assert check_run_graph(Graph.load(str(G))) == []

# ------------------------------------------------------------------ the check notices a broken graph
broken = Graph()
broken.add_node("001", "task", current_state="start")
broken.add_node("origin:a", "origin", text="fix it")                                # no originates edge
broken.add_node("move:001:1", "move", seq="1")                                      # no belongs_to
broken.add_node("lookup:x", "lookup")                                               # no belongs_to
broken.add_node("idea:1", "idea", text="One thing; and another.")                   # bundled, cut off
broken.add_node("documentation:1", "documentation", text="A fact.")                 # no source, cut off
broken.add_node("answer:001:1", "answer")                                           # exempt
got = " | ".join(check_run_graph(broken))
for want in ("exactly one origin", "move:001:1 does not belong", "lookup:x does not belong", "idea:1 is not atomic",
             "documentation:1 is documentation with no source", "idea:1 is not connected", "documentation:1 is not connected"):
    assert want in got, (want, got)
assert "answer:001:1" not in got

# ------------------------------------------------------------------ guard: only the chain writes a run graph
def guard(command, **env):
    p = subprocess.run([str(HOOKS / "guards" / "knowledge_graph_guard.sh")], capture_output=True, text=True,
                       input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
                       env={**{k: v for k, v in os.environ.items() if k != "AMANUENSIS_KEEPER"}, **env})
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout).get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


persistent = ROOT / "Persistent" / "knowledge_graphs" / "proj.json"
for verb in ("create.py node", "update.py node", "create.py edge"):
    assert guard(f"python3 {verb} {G} x"), f"{verb} on a run graph is denied outside the chain"
    assert not guard(f"python3 {verb} {G} x", AMANUENSIS_KEEPER="1"), f"{verb} is allowed inside the chain"
assert not guard(f"python3 read.py node {G}"), "reading stays open"
assert not guard(f"python3 {PLUGIN}/skills/task/fsm/transition.py --graph {G} --task 001 --show")
assert not guard(f"python3 create.py node {persistent} x --type solution"), "the persistent graph is not a run graph"
assert guard(f"cat {G}") and guard(f"cat {G}", AMANUENSIS_KEEPER="1"), "a raw read of it stays denied for everyone"

# ------------------------------------------------------------------ the chain: cursor and failure marker
STUB = ROOT / "bin"
STUB.mkdir()
(STUB / "claude").write_text(r"""#!/bin/sh
# Stands in for headless `claude -p`. STUB_FAIL=<stage> makes that stage exit 1.
# STUB_KEEP=none makes the curator keep nothing. The keeper writes its chunks with create.py.
prompt="$2"
val() { printf '%s\n' "$prompt" | sed -n "s/^$1=//p"; }
case "$prompt" in
  *"# graph-info-parser"*) a=parser; wc -c <"$(val RAW)" | tr -d ' ' >"$STUB_DIR/raw_size"
    printf '{"id":"idea:c%s","text":"The keeper wrote this."}\n' "$(date +%s%N)" >"$(val OUT)" ;;
  *"# graph-curator"*) a=curator; : >"$(val OUT)"
    if [ "$STUB_KEEP" = none ]; then : >"$(val KEPT)"; else cp "$(val PARSED)" "$(val KEPT)"; fi ;;
  *"# graph-keeper"*) a=keeper
    if [ "$STUB_FAIL" != keeper ]; then
      while read -r line; do
        (cd "$SCRIPTORIUM_ROOT/lib/knowledge_graphs" && python3 create.py node "$(val GRAPH)" \
          "$(printf '%s' "$line" | jq -r .id)" --type idea --attr "text=$(printf '%s' "$line" | jq -r .text)" \
          --belongs-to "$(val TASK_ID)")
      done <"$(val PARSED)"
    fi ;;
esac
echo "$a AK=$AMANUENSIS_KEEPER" >>"$STUB_DIR/calls"
[ "$STUB_FAIL" = "$a" ] && exit 1
exit 0
""")
(STUB / "claude").chmod(0o755)
os.environ["PATH"] = f"{STUB}:{os.environ['PATH']}"
os.environ["STUB_DIR"] = str(ROOT)

state(G, "complex_look")
tasks = GRAPHS.parent
keeper, runlog, done = tasks / "keeper", tasks / "logs" / "currGraph001.log", tasks / "keeper" / "currGraph001.done"
keeper.mkdir()
transcript = ROOT / "session.jsonl"
long = "The chain reads the run log and writes what it finds. " * 12


def turn(t):
    with transcript.open("a") as f:
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}) + "\n")


def chain(**env):
    calls = ROOT / "calls"
    calls.unlink(missing_ok=True)
    e = {**os.environ, "PLUGIN_ROOT": str(PLUGIN), "GRAPH": str(G), "TASK_ID": "001", "REPO": "/r", "TRANSCRIPT": str(transcript),
         "KEEPER_DIR": str(keeper), "KEY": SESSION, "MIN_CHARS": "400", "RUN_LOG": str(runlog), "DONE": str(done),
         "SCRIPTORIUM_ROOT": str(ROOT), "STUB_FAIL": "", "STUB_KEEP": "", **env}
    p = subprocess.run([str(HOOKS / "task" / "lib" / "curate_chain.sh")], capture_output=True, text=True, env=e)
    return p.returncode, (calls.read_text().split("\n")[:-1] if calls.exists() else [])


def failures():
    return sorted(n.id for n in Graph.load(str(G)).nodes.values() if n.type == "curation_failure")


turn("Finding one. " + long)
rc, calls = chain(STUB_FAIL="keeper")
assert rc == 1 and [c.split()[0] for c in calls] == ["parser", "curator", "keeper"], (rc, calls)
assert all(c.endswith("AK=1") for c in calls), "the chain marks every stage"
assert not done.exists(), "the keeper failed: the cursor does not move"
assert runlog.read_text().count("Finding one.") == 1, "the log holds the transcript anyway"
assert failures() == ["curation_failure:001:keeper:0"], failures()
assert check_run_graph(Graph.load(str(G))) == [], "a marker is itself connected and atomic"
assert "curation: 1 failure(s)" in runtime.show(str(G))

rc, calls = chain(STUB_FAIL="keeper")
assert failures() == ["curation_failure:001:keeper:0"], "the same failure at the same place is recorded once"

rc, calls = chain()
assert rc == 0 and [c.split()[0] for c in calls] == ["parser", "curator", "keeper"], (rc, calls)
assert int((ROOT / "raw_size").read_text()) == runlog.stat().st_size, "the failed slice is cut again, whole"
assert int(done.read_text()) == runlog.stat().st_size and not (keeper / "currGraph001.done.pending").exists(), "the cursor moves on success"
assert any(n.type == "idea" and n.id.startswith("idea:c") for n in Graph.load(str(G)).nodes.values())
assert check_run_graph(Graph.load(str(G))) == []

rc, calls = chain()
assert rc == 0 and not calls, "nothing new: no stage runs"

turn("Finding two. " + long)
rc, calls = chain(STUB_FAIL="parser")
assert rc == 1 and calls == ["parser AK=1"] and int(done.read_text()) < runlog.stat().st_size, (rc, calls)
assert "curation_failure:001:parser:%s" % done.read_text() in failures(), failures()
rc, calls = chain(STUB_KEEP="none")
assert rc == 0 and [c.split()[0] for c in calls] == ["parser", "curator"], "nothing kept: the keeper is not called"
assert int(done.read_text()) == runlog.stat().st_size, "a round with nothing to write still moves the cursor"

# ------------------------------------------------------------------ the live run of a session
def find(session, **env):
    p = sh(["bash", "-c", f'plugin_root="{PLUGIN}"; session_id="{session}"; source "$plugin_root/hooks/task/active_run.sh"; '
                          'echo "$task_graph_file|$task_id"'], env=env)
    assert p.returncode == 0, p.stderr
    f, t = p.stdout.strip().split("|")
    return Path(f).name if f else "", t


def find_py(session):
    try:
        return Path(runtime.find_run(session)[0]).name
    except runtime.Refused:
        return ""


for f in GRAPHS.glob("currGraph*"):
    f.unlink()
old = new_run("currGraph002.json", "s-two")
assert find("s-two") == ("currGraph002.json", "002") and find_py("s-two") == "currGraph002.json"
for finished in ("end", "abandoned", "abandoned@complex"):
    state(old, finished)
    assert find("s-two") == ("", "") and find_py("s-two") == "", f"a run in {finished} is finished"
    assert find("s-two", include_finished="1") == ("currGraph002.json", "002"), "the last move's drain still finds it"
state(old, "end@complex")
assert find("s-two") == ("currGraph002.json", "002"), "end@<branch> is not finished: `end` is still to come"
state(old, "end")
new = new_run("currGraph003.json", "s-two")
os.utime(old, (new.stat().st_mtime + 100,) * 2)  # the finished run was written last
assert find("s-two") == ("currGraph003.json", "003") and find_py("s-two") == "currGraph003.json", "a new /task in the same session"

print("ok")
