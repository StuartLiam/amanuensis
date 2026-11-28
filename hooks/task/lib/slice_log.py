#!/usr/bin/env python3
"""Cut the part of a run's log the graph has not taken yet into a slice file.

    slice_log.py <log_file> <done_file> <out_file> [min_chars]

The done file holds a byte offset into the log: everything before it is in the graph.
The log from there to its end becomes out_file, and that end offset is written to
<done_file>.pending. The done file itself is not touched. curate_chain.sh moves pending
over it only after graph-keeper succeeds, so a failed round is cut again next time.
Exit 1 with nothing written when the part is under min_chars (default 400), so small
state hops pile up into one useful slice.
"""
import sys
from pathlib import Path

MIN_CHARS = 400


def main(log_file: str, done_file: str, out_file: str, min_chars: str = str(MIN_CHARS)) -> int:
    log, done = Path(log_file), Path(done_file)
    start = int(done.read_text() or 0) if done.exists() else 0
    data = log.read_bytes()[start:] if log.exists() else b""
    if len(data.decode(errors="replace")) < int(min_chars):
        return 1
    Path(out_file).write_bytes(data)
    Path(f"{done_file}.pending").write_text(str(start + len(data)))
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit("usage: slice_log.py <log_file> <done_file> <out_file> [min_chars]")
    sys.exit(main(*sys.argv[1:]))
