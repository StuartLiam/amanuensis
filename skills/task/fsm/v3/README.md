# `/task` state machine v3

The live `/task` machine, read by `../transition.py` (through `../runtime.py`) and `hooks/task/allowed_actions_guard.sh`. v2 is removed. The docs below are stubs.

## Files

- `DESIGN.md`: why v3, what changes from v2
- `SCHEMA.md`: node/edge types and attrs
- `MIGRATION.md`: v2 to v3 cutover
- `PLAN.md`: implementation phases
- `states/`: one file per state, what it does
- `state_machine_v3_primitives.jsonl`: type vocabulary (`state` and `transition`)
- `state_machine_v3.jsonl`: the machine (`start`, `determine_repo_type`, `repo_*`, `classify`, `reclassify`, `class_0` to `class_4`, `unbuilt`, `abandoned`, complex branch (`complex_*`, `end@complex`, `blocked@complex`, `abandoned@complex`), simple branch (`simple_*`, `end@simple`, `blocked@simple`, `abandoned@simple`), trivial branch (`trivial_*`, `end@trivial`, `blocked@trivial`, `abandoned@trivial`), `end`)
