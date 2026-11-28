"""The /task run may use only the tools its state lists, and Bash may not change files in a state
without Edit and Write. Checked against every state in skills/task/fsm/v3/state_machine_v3.jsonl,
through hooks/task/allowed_actions_guard.sh, plus a table of Bash commands through
hooks/task/lib/bash_writes.py.

The states come from the machine file, so a state added later is covered without editing this.
Runs under a scratch SCRIPTORIUM_ROOT, like test_hooks.py.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
REAL_SCRIPTORIUM = Path(os.environ.get("SCRIPTORIUM_ROOT", Path.home() / "Documents/Code/scriptorium"))
ROOT = Path(tempfile.mkdtemp(prefix="perms-test-"))
GRAPHS = ROOT / "Lectern" / "proj" / "tasks" / "graphs"
GRAPHS.mkdir(parents=True)
(ROOT / "lib").symlink_to(REAL_SCRIPTORIUM / "lib")
os.environ["SCRIPTORIUM_ROOT"] = str(ROOT)
os.environ["CLAUDE_PLUGIN_ROOT"] = str(PLUGIN)

sys.path.insert(0, str(PLUGIN / "skills" / "task" / "fsm"))
sys.path.insert(0, str(PLUGIN / "skills" / "task" / "taskgraph"))
sys.path.insert(0, str(PLUGIN / "hooks" / "task" / "lib"))
import bash_writes  # noqa: E402
import new_taskgraph  # noqa: E402
import runtime  # noqa: E402
from runtime import Graph  # noqa: E402

SESSION = "perms-session"
GRAPH = GRAPHS / "currGraph001.json"
GUARD = str(PLUGIN / "hooks" / "task" / "allowed_actions_guard.sh")
new_taskgraph.scaffold(GRAPH, "001", "test", SESSION, "/r", GRAPHS)

STATES = {n: a["allowed_actions"] for n, a in runtime.M.nodes.items() if a.get("allowed_actions")}
UNGATED = [n for n, a in runtime.M.nodes.items() if not a.get("allowed_actions")]
assert len(STATES) > 50 and UNGATED, "the machine file has gated and ungated states"
assert all(("Edit" in a) == ("Write" in a) for a in STATES.values()), \
    "a state lists Edit and Write together, or neither: the Bash write rule treats either as the right to write"
OTHER_TOOLS = ["NotebookEdit", "Agent", "WebFetch", "WebSearch", "CronCreate", "mcp__x__y"]


def stamp(**attrs):
    with Graph.locked(str(GRAPH)) as g:
        g.nodes["001"].attrs.update(attrs)


def call(tool, session=SESSION, **inp):
    payload = {"tool_name": tool, "session_id": session, "tool_input": inp}
    p = subprocess.run([GUARD], input=json.dumps(payload), capture_output=True, text=True, env=dict(os.environ))
    assert p.returncode == 0, p.stderr
    out = json.loads(p.stdout) if p.stdout.strip() else {}
    hs = out.get("hookSpecificOutput", {})
    return hs.get("permissionDecision") == "deny", hs.get("permissionDecisionReason", "")


def denied(tool, **inp):
    return call(tool, **inp)[0]


# ------------------------------------------------------------------ every gated state, every tool it does not list
WRITE = "echo x > notes.txt"
swept = set()
for state, allowed in sorted(STATES.items()):
    stamp(current_state=state)
    can_write = "Edit" in allowed or "Write" in allowed
    # The tools that differ between states are checked in every state.
    for tool in ("Edit", "Write", "AskUserQuestion"):
        assert denied(tool, file_path="/r/x", question="q") == (tool not in allowed), (state, tool)
    assert denied("Bash", command=WRITE) == (not can_write), f"Bash write in {state}"
    # The rest only once per distinct tool list.
    if tuple(allowed) not in swept:
        swept.add(tuple(allowed))
        for tool in ("Read", "Grep", "Glob", "Bash", "TodoWrite", "Skill", "ToolSearch"):
            assert denied(tool, file_path="/r/x", command="ls") == (tool not in allowed), (state, tool)
        for tool in OTHER_TOOLS:
            assert denied(tool), f"{tool} is in no state's list, so {state} denies it"
        assert not denied("Bash", command="cat f | sed -n 1,5p > /tmp/scratch.txt"), f"a scratch redirect is fine in {state}"
        assert not denied("Bash", command="ls -la 2>&1"), state
stamp(current_state="complex_look")
why = call("Bash", command=WRITE)[1]
assert "complex_look" in why and "redirects to notes.txt" in why and "machine-file edit" in why, why
assert "complex_look" in call("Edit", file_path="/r/x")[1], "a denied tool names the state"

# ------------------------------------------------------------------ a state with no list is not gated (documented: it is not a working state)
for state in UNGATED:
    stamp(current_state=state)
    assert not denied("Edit", file_path="/r/x") and not denied("Bash", command=WRITE), state

# ------------------------------------------------------------------ the guard stands aside when it should
stamp(current_state="complex_look")
assert not denied("Bash", command="ls", session="another-session"), "another session has no run"
assert not denied("Edit", session="another-session", file_path="/r/x")
stamp(machine_version="2")
assert not denied("Edit", file_path="/r/x") and not denied("Bash", command=WRITE), "a run that is not v3 is not gated"
stamp(machine_version="3")
assert denied("Edit", file_path="/r/x")
for finished in ("end", "abandoned", "abandoned@complex"):
    stamp(current_state=finished)
    assert not denied("Edit", file_path="/r/x") and not denied("Bash", command=WRITE), f"{finished}: the run is over"
stamp(current_state="complex_look")
assert call("", command="ls")[0] is False, "no tool name: nothing to gate"
p = subprocess.run([GUARD], input="not json", capture_output=True, text=True, env=dict(os.environ))
assert p.returncode == 0 and p.stdout.strip() == "{}", "garbage input passes through, not a crash"
assert not denied("Bash"), "a Bash call with no command is not a write"

# ------------------------------------------------------------------ Bash in a read-only state: what is a write
stamp(current_state="complex_look")
DENY = [
    "echo hi > f.txt", "echo hi>>f.txt", "echo hi &> f", "cat a | tee out.txt", "cp a b", "mv a b", "mv a /tmp/b", "rm -rf build",
    "touch x", "mkdir out", "ln -s a b", "chmod +x f", "dd if=/dev/zero of=f", "sed -i 's/a/b/' f", "sed -ni p f",
    "perl -pi -e 's/a/b/' f", "find . -name '*.pyc' -delete", "find . -exec rm {} \\;", "ls | xargs rm",
    "python3 -c \"open('f','w').write('x')\"", "python3 - <<'EOF'\nfrom pathlib import Path\nPath('f').write_text('x')\nEOF",
    "python3 - <<'EOF'\nimport os\nos.remove('f')\nEOF", "node -e \"require('fs').writeFileSync('f','x')\"",
    "cat > f <<'EOF'\nhello\nEOF", "bash -c 'echo x > f'", "echo $(rm f)", "echo `touch f`", "ls && rm f", "ls; touch f",
    "FOO=1 sudo rm f", "cp a /tmp/b /repo/c", "git status; rm x", "ls\nrm x", "bash <<'EOF'\nrm f\nEOF", "sh <<'EOF'\necho x > f\nEOF",
    f"python3 {PLUGIN}/skills/task/fsm/transition.py --session s x; rm y",
]
ALLOW = [
    "ls -la", "grep -n '>' file", "grep -rn 'a > b' .", "cat f | head", "git status", "sed -n 1,5p f", "find . -name '*.py'",
    "python3 skills/task/fsm/transition.py --session s --show", "python3 x.py 2>&1", "python3 x.py > /dev/null 2>&1",
    "python3 x.py 2>/dev/null", "echo hi > /tmp/x.txt", "mkdir -p /tmp/a/b", "rm -rf /tmp/a", "cp a /tmp/b", "echo \"a > b\"",
    "python3 - <<'EOF'\nx = [1, 2]\nprint(len(x) > 1)\nEOF", "python3 -c \"print(1 > 0)\"", "wc -l f; head f", "cd /d && ls",
    "CLAUDE_PLUGIN_ROOT=$PWD python3 a/lookup.py skip g --query q && python3 a/transition.py --session s x",
    "tee", "diff a b", "python3 -c \"import sys; sys.stdout.write('x')\"", "ls -la | wc -l", "true &", "echo a 2>&1 | cat",
    "for f in *.py; do wc -l $f; done", "cat <<'EOF'\nhello > world\nEOF", "bash -c 'ls'", "mktemp -d",
    "bash skills/task/run_tests.sh 2>&1 | tail -20",
]
for c in DENY:
    assert bash_writes.check(c), f"looks like a write: {c!r}"
    assert denied("Bash", command=c), f"the guard denies {c!r}"
for c in ALLOW:
    assert not bash_writes.check(c), f"does not look like a write: {c!r} ({bash_writes.check(c)})"
    assert not denied("Bash", command=c), f"the guard allows {c!r}"

# The same commands are fine where the state may edit.
stamp(current_state="complex_exec_step")
assert all(not denied("Bash", command=c) for c in DENY[:8]), "a state with Edit and Write may write through Bash too"

print("ok")
