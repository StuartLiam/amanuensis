"""Each /task hook, fed a payload on stdin against a scratch run.

The scratch run lives under a temp SCRIPTORIUM_ROOT/Lectern/<project>/tasks/graphs, the
layout hooks/task/active_run.sh searches, so no test touches the real Lectern or Persistent.
Payload fixtures are hooks/task/fixtures/*.json -- see their _provenance note: they are the
documented shapes, not captured from a live session.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
HOOKS = PLUGIN / "hooks"
FIX = Path(__file__).resolve().parent / "fixtures"
REAL_SCRIPTORIUM = Path(os.environ.get("SCRIPTORIUM_ROOT", Path.home() / "Documents/Code/scriptorium"))

# A scratch scriptorium: the real lib (the graph code) linked in, an empty Lectern of our own.
ROOT = Path(tempfile.mkdtemp(prefix="hooks-test-"))
GRAPHS = ROOT / "Lectern" / "proj" / "tasks" / "graphs"
GRAPHS.mkdir(parents=True)
(ROOT / "lib").symlink_to(REAL_SCRIPTORIUM / "lib")
os.environ["SCRIPTORIUM_ROOT"] = str(ROOT)
os.environ["CLAUDE_PLUGIN_ROOT"] = str(PLUGIN)

sys.path.insert(0, str(PLUGIN / "skills" / "task" / "fsm"))
sys.path.insert(0, str(PLUGIN / "skills" / "task" / "taskgraph"))
import new_taskgraph  # noqa: E402
import runtime  # noqa: E402
from runtime import Graph  # noqa: E402

SESSION = "hook-session"
GRAPH = GRAPHS / "currGraph001.json"


def payload(name: str, **over) -> dict:
    d = json.loads((FIX / f"{name}.json").read_text())
    d.pop("_provenance", None)
    d["session_id"] = SESSION
    d.update(over)
    return d


def hook(rel: str, data: dict):
    p = subprocess.run([str(HOOKS / rel)], input=json.dumps(data), capture_output=True, text=True, env=dict(os.environ))
    assert p.returncode == 0, f"{rel} exited {p.returncode}: {p.stderr}"
    return (json.loads(p.stdout) if p.stdout.strip() else {}), p.stderr


def denied(out) -> bool:
    return out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


def reason(out) -> str:
    return out["hookSpecificOutput"]["permissionDecisionReason"]


def tool(name, **inp) -> dict:
    return {"tool_name": name, "session_id": SESSION, "tool_input": inp}


def new_run(*path) -> None:
    """A fresh run for SESSION, walked along `path` from start."""
    for f in GRAPHS.glob("currGraph*"):
        f.unlink()
    new_taskgraph.scaffold(GRAPH, "001", "test", SESSION, "/r", GRAPHS)
    for s in path:
        runtime.advance(str(GRAPH), "001", s)


def stamp(**kw) -> None:
    with Graph.locked(str(GRAPH)) as g:
        g.nodes["001"].attrs.update(kw)


def answers():
    return [n for n in Graph.load(str(GRAPH)).nodes.values() if n.type == "answer"]


TO_LOOK = ["determine_repo_type", "repo_python", "classify", "class_0", "trivial_frame", "trivial_look"]

# ------------------------------------------------------------------ allowed_actions_guard
G = "task/allowed_actions_guard.sh"
for f in GRAPHS.glob("currGraph*"):
    f.unlink()
assert not denied(hook(G, tool("Edit", file_path="/r/x"))[0]), "no run, nothing gated"

new_run(*TO_LOOK)
assert denied(hook(G, tool("Edit", file_path="/r/x"))[0]), "trivial_look is read only"
assert "trivial_look" in reason(hook(G, tool("Write", file_path="/r/x"))[0])
assert not denied(hook(G, tool("Read", file_path="/r/x"))[0])
assert not denied(hook(G, tool("Bash", command="ls"))[0])

new_run(*TO_LOOK, "trivial_baseline", "trivial_do")
assert not denied(hook(G, tool("Edit", file_path="/r/x"))[0]), "trivial_do may edit"

new_run()
assert denied(hook(G, tool("Edit", file_path="/r/x"))[0]), "start is read only"

new_run("determine_repo_type")
stamp(machine_version="2")
assert not denied(hook(G, tool("Edit", file_path="/r/x"))[0]), "a run that is not v3 is not gated"

# ------------------------------------------------------------------ state_transition_guard
T = "task/state_transition_guard.sh"
sets = "python3 update.py g.json --attr current_state=end"
assert denied(hook(T, tool("Bash", command=sets))[0])
ok = f"python3 {PLUGIN}/skills/task/fsm/transition.py g.json 001 current_state=x"
assert not denied(hook(T, tool("Bash", command=ok))[0])
assert denied(hook(T, tool("Bash", command=ok + "; rm -rf x"))[0]), "chained onto a transition"
assert not denied(hook(T, tool("Bash", command="ls"))[0])

# ------------------------------------------------------------------ stamp_approval (records answers)
A = "task/stamp_approval.sh"
new_run(*TO_LOOK, "trivial_report", "trivial_ask_accept")
assert not answers()
hook(A, payload("ask_approved"))
got = answers()
assert len(got) == 1 and got[0].attrs["state"] == "trivial_ask_accept" and got[0].attrs["label"].startswith("Approve"), got
assert runtime.advance(str(GRAPH), "001", "end@trivial")[0] == 0, "the recorded answer opens the human state"

new_run(*TO_LOOK, "trivial_report", "trivial_ask_accept")
hook(A, payload("ask_declined"))
assert len(answers()) == 1 and answers()[0].attrs["label"] == "Change"
hook(A, payload("ask_approved", tool_response={"weird": True}))
assert len(answers()) == 1, "an answer in an unknown shape records nothing"

new_run(*TO_LOOK)
stamp(machine_version="2")
hook(A, payload("ask_approved"))
assert not answers(), "a run that is not v3 records nothing"

# ------------------------------------------------------------------ knowledge_graph_guard
K = "guards/knowledge_graph_guard.sh"
assert denied(hook(K, tool("Bash", command="python3 skills/task/fsm/record_answer.py g.json q a"))[0])
graph_ref = f"python3 {PLUGIN}/skills/task/fsm/transition.py {GRAPH} 001 --show"
assert not denied(hook(K, tool("Bash", command=graph_ref))[0])
assert denied(hook(K, tool("Bash", command=f"cat {GRAPH}"))[0])
assert denied(hook(K, tool("Read", file_path=str(GRAPH)))[0])

# ------------------------------------------------------------------ auto_scaffold_run
S = "task/auto_scaffold_run.sh"
for f in GRAPHS.glob("currGraph*"):
    f.unlink()
counter = ROOT / ".counter"
os.environ["AMANUENSIS_TASK_COUNTER"] = str(counter)
repo = Path(tempfile.mkdtemp(prefix="repo-"))
subprocess.run(["git", "init", "-q", str(repo)], check=True)
p = subprocess.run([str(HOOKS / S)], input=json.dumps({"session_id": SESSION, "tool_name": "Skill",
                   "tool_input": {"skill": "task", "args": "fix a typo"}}), capture_output=True, text=True,
                   env=dict(os.environ), cwd=repo)
assert p.returncode == 0, p.stderr
made = list((ROOT / "Lectern" / repo.name / "tasks" / "graphs").glob("currGraph*.json"))
assert len(made) == 1, made
t = runtime.task_node(Graph.load(str(made[0])))
assert t.attrs["machine_version"] == "3" and t.attrs["current_state"] == "start" and t.attrs["title"] == "fix a typo", t.attrs
cli = [sys.executable, str(PLUGIN / "skills" / "task" / "fsm" / "transition.py"), "--session", SESSION]
r = subprocess.run(cli + ["--show"], capture_output=True, text=True, env=dict(os.environ))
assert r.returncode == 0 and "state: start" in r.stdout and "determine_repo_type" in r.stdout, r
r = subprocess.run(cli + ["determine_repo_type"], capture_output=True, text=True, env=dict(os.environ))
assert r.returncode == 0 and "M-determine-repo-type" in r.stdout, r
p = subprocess.run([str(HOOKS / S)], input=json.dumps({"session_id": SESSION, "tool_name": "Skill",
                   "tool_input": {"skill": "task"}}), capture_output=True, text=True, env=dict(os.environ), cwd=repo)
assert len(list((ROOT / "Lectern" / repo.name / "tasks" / "graphs").glob("currGraph*.json"))) == 1, "one run per session"

# UserPromptSubmit: a typed /task scaffolds with no Skill tool call; anything else does not.
graphs = ROOT / "Lectern" / repo.name / "tasks" / "graphs"
def prompt_hook(session, prompt):
    return subprocess.run([str(HOOKS / S)], input=json.dumps({"session_id": session, "hook_event_name": "UserPromptSubmit",
                          "prompt": prompt, "cwd": str(repo)}), capture_output=True, text=True, env=dict(os.environ), cwd="/")
def graph_count():
    return len(list(graphs.glob("currGraph*.json")))
p = prompt_hook("s-plain", "fix the typo in README")
assert p.returncode == 0 and graph_count() == 1, "a prompt that is not /task must not scaffold"
p = prompt_hook("s-tasklike", "/taskbar is broken")
assert p.returncode == 0 and graph_count() == 1, "/taskbar is not /task"
p = prompt_hook("s-typed", "/task add a retry to the fetcher")
assert p.returncode == 0, p.stderr
assert graph_count() == 2, "typed /task must scaffold"
typed = [Graph.load(str(f)) for f in graphs.glob("currGraph*.json")]
typed = [runtime.task_node(g) for g in typed if runtime.task_node(g).attrs["session_id"] == "s-typed"]
assert len(typed) == 1 and typed[0].attrs["title"] == "add a retry to the fetcher", typed
p = prompt_hook("s-typed", "/task add a retry to the fetcher")
assert p.returncode == 0 and graph_count() == 2, "prompt path is one run per session too"
p = prompt_hook("s-bare", "/amanuensis:task")
assert p.returncode == 0 and graph_count() == 3, p.stderr

# ------------------------------------------------------------------ drain_transcript
D = [sys.executable, str(HOOKS / "task" / "lib" / "drain_transcript.py")]
work = Path(tempfile.mkdtemp(prefix="drain-"))


def rec(kind, *content, **kw):
    return json.dumps({"type": kind, "message": {"content": list(content)}, **kw}) + "\n"


def text(t):
    return {"type": "text", "text": t}


long = "The keeper reads a queue of tool events. " * 12
tr = work / "t.jsonl"
tr.write_text(rec("user", text("Base directory for this skill: /x\n" + long))
              + rec("assistant", {"type": "thinking", "thinking": "hmm"}, text("Conclusion: " + long),
                    {"type": "tool_use", "name": "Grep", "input": {"pattern": "queue"}})
              + rec("user", {"type": "tool_result", "content": "a.py:3: queue = []"}, isSidechain=True)
              + '{"type": "assistant", "message": {"content": [{"type": "te')  # half-written last line
cur, runlog = work / "cur", work / "logs" / "run.log"
assert subprocess.run(D + [str(tr), str(cur), str(runlog)]).returncode == 0
body = runlog.read_text()
assert "ASSISTANT: Conclusion" in body and "CALL Grep" in body, body
assert "Base directory" not in body and "hmm" not in body and "queue = []" not in body, "skill text, thinking and sidechains are left out"
assert int(cur.read_text()) < tr.stat().st_size, "the half-written line is not consumed"
assert subprocess.run(D + [str(tr), str(cur), str(runlog)]).returncode == 0
assert runlog.read_text() == body, "nothing new: nothing appended"
with tr.open("a") as f:
    f.write('xt", "text": "Later."}]}}\n')
assert subprocess.run(D + [str(tr), str(cur), str(runlog)]).returncode == 0
assert runlog.read_text().startswith(body) and runlog.read_text().endswith("ASSISTANT: Later.\n"), "the log only grows"
assert int(cur.read_text()) == tr.stat().st_size

# slice_log: cuts the log from the done offset, and moves nothing itself.
SL = [sys.executable, str(HOOKS / "task" / "lib" / "slice_log.py")]
done, sl = work / "done", work / "slice"
assert subprocess.run(SL + [str(runlog), str(done), str(sl)]).returncode == 0, "the log is over the default minimum"
assert sl.read_text() == runlog.read_text() and not done.exists(), "the done file is only written by the chain"
assert int((work / "done.pending").read_text()) == runlog.stat().st_size
done.write_text((work / "done.pending").read_text())
assert subprocess.run(SL + [str(runlog), str(done), str(work / "slice2"), "1"]).returncode == 1, "nothing after done"
assert not (work / "slice2").exists()
with runlog.open("a") as f:
    f.write("ASSISTANT: short\n")
assert subprocess.run(SL + [str(runlog), str(done), str(work / "slice2")]).returncode == 1, "under the minimum: done holds"
assert subprocess.run(SL + [str(runlog), str(done), str(work / "slice2"), "1"]).returncode == 0
assert (work / "slice2").read_text() == "ASSISTANT: short\n"

# ------------------------------------------------------------------ curate_graph (starts the curation chain)
import fcntl  # noqa: E402
import time  # noqa: E402

C = "task/curate_graph.sh"
stubs = work / "bin"
stubs.mkdir()
stub_log = work / "stub.log"
(stubs / "claude").write_text(r"""#!/bin/sh
# Stands in for headless `claude -p`: names the agent from its prompt and does that agent's file I/O.
prompt="$2"
val() { printf '%s\n' "$prompt" | sed -n "s/^$1=//p"; }
case "$prompt" in
  *"# graph-info-parser"*) a=parser; printf '{"type":"idea","id":"i1","text":"x","edges":[]}\n' >"$(val OUT)" ;;
  *"# graph-curator"*) a=curator; cp "$(val PARSED)" "$(val KEPT)"; : >"$(val OUT)" ;;
  *"# graph-keeper"*) a=keeper ;;
  *) a=unknown ;;
esac
echo "$a AK=$AMANUENSIS_KEEPER parsed=$(val PARSED) raw=$(val RAW)" >>"$STUB_LOG"
""")
(stubs / "claude").chmod(0o755)
os.environ["PATH"] = f"{stubs}:{os.environ['PATH']}"
os.environ["STUB_LOG"] = str(stub_log)

big = work / "session.jsonl"  # one transcript that only grows, as a real one does
big.write_text(rec("assistant", text("ok")))
keeper_dir = GRAPHS.parent / "keeper"
move = f"python3 {PLUGIN}/skills/task/fsm/transition.py --session {SESSION} classify"


def fire(command, transcript=big, **env):
    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return hook(C, {**tool("Bash", command=command), "transcript_path": str(transcript)})[0]
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None) if v is None else os.environ.update({k: v})


def settle():
    """Wait until no chain holds the session lock."""
    lock = keeper_dir / f"{SESSION}.lock"
    for _ in range(100):
        if lock.exists():
            with lock.open("w") as fh:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except OSError:
                    pass
        time.sleep(0.1)
        if not lock.exists():
            time.sleep(0.2)
    raise AssertionError("chain did not finish")


def calls():
    return stub_log.read_text().splitlines() if stub_log.exists() else []


new_run(*TO_LOOK)
fire("ls")
fire(move + " --show")
fire(move, AMANUENSIS_KEEPER="1")
assert not calls() and not keeper_dir.exists(), "not a move, a --show, or a chain's own call: nothing starts"

fire(move)
settle()
assert not calls(), "a slice under the minimum waits"
with big.open("a") as f:
    f.write(rec("assistant", text("Finding: " + long)))

fire(move)
settle()
got = calls()
assert [c.split()[0] for c in got] == ["parser", "curator", "keeper"], got
assert all("AK=1" in c for c in got), "every stage runs marked as a chain"
assert "raw=" + str(keeper_dir / f"{SESSION}.slice") in got[0] and "parsed=" + str(keeper_dir / f"{SESSION}.kept") in got[2], got
assert not list(keeper_dir.glob("*.slice")) and not list(keeper_dir.glob("*.parsed")), "the chain cleans up its files"

stub_log.unlink()
fire(move)
settle()
assert not calls(), "the same transcript is not drained twice"

with (keeper_dir / f"{SESSION}.lock").open("w") as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    with big.open("a") as f:
        f.write(rec("assistant", text("More: " + long)))
    fire(move)
    time.sleep(0.5)
    assert not calls(), "a chain already running: the move just returns"
fire(move)
settle()
assert len(calls()) == 3, "the next move picks up what the held lock skipped"

stub_log.unlink()
with big.open("a") as f:
    f.write(rec("assistant", text("Tail.")))
fire(move)
settle()
assert not calls(), "a small tail waits"
fire(f"python3 {PLUGIN}/skills/task/fsm/transition.py --session {SESSION} end@trivial")
settle()
assert len(calls()) == 3, "the last move drains the tail however small"

stub_log.unlink()
hook(C, {**tool("Bash", command=move), "session_id": "no-such-session", "transcript_path": str(big)})
time.sleep(0.5)
assert not calls(), "no run for this session: nothing starts"

# The move that finishes a run lands it in `end`, where active_run.sh no longer sees it. Its drain must still run.
stub_log.unlink(missing_ok=True)
with big.open("a") as f:
    f.write(rec("assistant", text("Wrap-up. " + long)))
stamp(current_state="end")
fire(f"python3 {PLUGIN}/skills/task/fsm/transition.py --session {SESSION} end")
settle()
assert len(calls()) == 3, "the move into end still drains"

# A move that cannot start the chain leaves a marker in the run's graph.
def marks():
    return sorted(n.id for n in Graph.load(str(GRAPH)).nodes.values() if n.type == "curation_failure")


assert not marks()
fire(move, transcript=work / "missing.jsonl")
assert marks() == ["curation_failure:001:no_transcript:-"], marks()
import shutil  # noqa: E402
if shutil.which("claude", path="/usr/bin:/bin") is None:
    fire(move, PATH="/usr/bin:/bin")
    assert marks() == ["curation_failure:001:no_claude:-", "curation_failure:001:no_transcript:-"], marks()

print("ok")
