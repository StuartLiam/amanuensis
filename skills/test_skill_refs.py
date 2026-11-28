"""Every script path and CLI flag a v3 state file names exists, and every skill the
machine names exists.

State files drift from the scripts they describe. This scans fsm/v3/states/*.md (and
the two machine skills the machine calls) for `${CLAUDE_PLUGIN_ROOT}/skills/...py` paths
and for the `--flags` that follow one on the same command, and fails when either is
missing from the target script's source."""
import json
import re
from pathlib import Path

SKILLS = Path(__file__).resolve().parent
PLUGIN = SKILLS.parent
STATES = SKILLS / "task" / "fsm" / "v3" / "states"
MACHINE = SKILLS / "task" / "fsm" / "v3" / "state_machine_v3.jsonl"
CMD = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/(skills/[\w./-]+?\.py)([^`\n]*)")
FLAG = re.compile(r"(?<![\w-])(--[a-z][a-z-]*)")

problems = []
checked = 0
docs = sorted(STATES.glob("*.md")) + [SKILLS / "M-estimate-complexity" / "SKILL.md", SKILLS / "M-determine-repo-type" / "SKILL.md"]
for md in docs:
    for m in CMD.finditer(md.read_text()):
        path = PLUGIN / m.group(1)
        checked += 1
        if not path.exists():
            problems.append(f"{md.name}: {m.group(1)} does not exist")
            continue
        src = path.read_text()
        for flag in FLAG.findall(m.group(2)):
            if flag not in src:
                problems.append(f"{md.name}: {m.group(1)} has no {flag}")

for line in MACHINE.read_text().splitlines():
    r = json.loads(line)
    skill = r.get("attrs", {}).get("skill") if r["kind"] == "node" else None
    if skill:
        checked += 1
        if not (SKILLS / skill / "SKILL.md").exists():
            problems.append(f"{r['id']}: skill {skill} has no SKILL.md")

assert checked > 10, checked
assert not problems, "\n".join(problems)
print("ok")
