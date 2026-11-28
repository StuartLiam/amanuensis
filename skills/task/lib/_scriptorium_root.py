"""The one Python-side default for SCRIPTORIUM_ROOT, imported by every
sibling script in this directory instead of each carrying its own copy.
hooks/task/lib/lectern_paths.sh carries the bash-side copy separately --
already singular there, nothing to centralize.
"""

import os
from pathlib import Path

SCRIPTORIUM_ROOT = Path(os.environ.get("SCRIPTORIUM_ROOT", Path.home() / "Documents/Code/scriptorium"))
