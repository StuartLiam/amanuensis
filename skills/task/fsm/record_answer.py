"""Records a human's answer to an AskUserQuestion on the run's task graph, as an
`answer` node stamped with the state and move it was given in. Run only by
hooks/task/stamp_approval.sh: knowledge_graph_guard.sh denies a model call naming it,
since a model recording its own answer would open every human state.

  record_answer.py <task-graph> <question> <label>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import runtime  # noqa: E402


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try:
        print(runtime.record_answer(str(Path(sys.argv[1]).resolve()), sys.argv[2], sys.argv[3]))
    except runtime.Refused as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
