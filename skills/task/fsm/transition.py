"""The only sanctioned way to advance a /task run. hooks/task/state_transition_guard.sh
denies any other write to a task node's current_state attr.

  transition.py --session <session-id> <to-state> [--because <node id>] [--note "..."]
  transition.py --session <session-id> --show
  transition.py --graph <task-graph> --task <task-id> <to-state> ...

The run is found from the session id (the one the SessionStart hook prints), or given
outright with --graph and --task. The machine is fsm/v3/state_machine_v3.jsonl. A move
needs an edge from the current state. An edge that reopens an earlier state needs
--because, the id of a node that shows why. A human state is left only after an
answered AskUserQuestion. A target that would be entered a third time goes to the
blocked state instead (exit 3). After a move it prints the new state's instructions and
the moves out of it. The work is fsm/runtime.py.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("to_state", nargs="?")
    p.add_argument("--session", help="find the run by session id")
    p.add_argument("--graph")
    p.add_argument("--task")
    p.add_argument("--because", help="the node id that justifies a reopen")
    p.add_argument("--note", help="why, on a move that needs saying")
    p.add_argument("--show", action="store_true", help="print the current state and its moves, change nothing")
    a = p.parse_args()
    try:
        if a.session:
            graph, task = runtime.find_run(a.session)
        elif a.graph and a.task:
            graph, task = str(Path(a.graph).resolve()), a.task
        else:
            p.error("give --session, or --graph and --task")
        if a.show or not a.to_state:
            print(runtime.show(graph))
            return
        code, text = runtime.advance(graph, task, a.to_state, a.because, a.note)
    except runtime.Refused as e:
        print(e, file=sys.stderr)
        sys.exit(e.code)
    print(text)
    sys.exit(code)


if __name__ == "__main__":
    main()
