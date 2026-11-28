"""engines.py: parsers against captured Treatise output, and the never-raises
contract when a binary is missing, exits nonzero, or prints garbage."""
import sys as _s, pathlib as _p; _s.path.insert(0, str(_p.Path(__file__).resolve().parents[1]))  # noqa: E702
import os
import stat
import tempfile
from pathlib import Path

from clients import engines

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures"
STUBS = FIX / "stubs"

# parsers, on output captured from the real binary
ax = engines.parse_entries((FIX / "treatise_axioms.txt").read_text())
assert [a.text for a in ax] == ["Every public function has a docstring", "Prefer pathlib over os.path"], ax
assert ax[0].scope == {"lang": "python"} and ax[0].note == "seed" and ax[0].id == "24f02a966d27af61"
assert engines.parse_entries((FIX / "treatise_axioms_empty.txt").read_text()) == []
assert engines.parse_entries((FIX / "treatise_query_empty.txt").read_text()) == []
pat = engines.parse_entries((FIX / "treatise_query_pattern.txt").read_text())
assert len(pat) == 1 and pat[0].kind == "pattern" and pat[0].text == "p2: pat two", pat
assert engines.parse_entries("garbage with no summary line\n") is None          # not Treatise output
assert engines.parse_entries("") is None

# with no engine installed, everything is None and nothing raises
os.environ.pop("TREATISE_BIN", None)
os.environ.pop("ATELIER_BIN", None)
old_path = os.environ["PATH"]
os.environ["PATH"] = "/nonexistent"
try:
    assert engines.probe() == {"treatise": None, "atelier": None}
    assert engines.treatise_axioms() is None and engines.treatise_query("x") is None
    assert engines.treatise_recheck("/tmp") is None
    assert engines.atelier_next("/tmp") is None and engines.atelier_widen("x") is None
    assert engines.atelier_spark("i", "/tmp", "b") is None and engines.atelier_mark("i", "done", "1") is False
finally:
    os.environ["PATH"] = old_path

# stubs on the path
os.environ["TREATISE_BIN"] = str(STUBS / "treatise")
os.environ["ATELIER_BIN"] = str(STUBS / "atelier")
try:
    assert engines.probe()["treatise"] and engines.probe()["atelier"]
    got = engines.treatise_axioms(path="/x")
    assert got and got[0].text.startswith("Every public")
    assert engines.treatise_query("docstring")[1].text == "Prefer pathlib over os.path"
    rc = engines.treatise_recheck("/x")
    assert rc is not None and rc.drifted == 0 and rc.verify_failed == 0
    os.environ["STUB_DRIFT"] = "1"
    rc = engines.treatise_recheck("/x")
    assert rc.drifted == 1 and rc.verify_failed == 1, rc
    del os.environ["STUB_DRIFT"]
    assert engines.atelier_next("/x")["id"] == "item-7"
    assert [c["technique"] for c in engines.atelier_widen("seed", 2)] == ["inversion", "analogy"]
    assert engines.atelier_mark("item-7", "done", "001") is True

    # nonzero exit, garbage output: None, no exception
    with tempfile.TemporaryDirectory() as d:
        bad = Path(d) / "treatise"
        bad.write_text("#!/usr/bin/env bash\necho 'not what you expected'\nexit 0\n")
        bad.chmod(bad.stat().st_mode | stat.S_IEXEC)
        os.environ["TREATISE_BIN"] = str(bad)
        assert engines.treatise_axioms() is None and engines.treatise_recheck("/x") is None
        bad.write_text("#!/usr/bin/env bash\nexit 3\n")
        assert engines.treatise_axioms() is None
        atel = Path(d) / "atelier"
        atel.write_text("#!/usr/bin/env bash\necho 'not json'\n")
        atel.chmod(atel.stat().st_mode | stat.S_IEXEC)
        os.environ["ATELIER_BIN"] = str(atel)
        assert engines.atelier_next("/x") is None and engines.atelier_widen("s") is None
finally:
    for k in ("TREATISE_BIN", "ATELIER_BIN", "STUB_DRIFT"):
        os.environ.pop(k, None)
print("ok")
