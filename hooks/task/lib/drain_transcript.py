#!/usr/bin/env python3
"""Append the part of a session transcript nobody has logged yet to the run's log, as plain text.

    drain_transcript.py <transcript.jsonl> <cursor_file> <log_file>

The cursor file holds a byte offset into the transcript. Everything after it, up to the
last complete line, is rendered and appended to log_file: the user's prompts, the assistant's
text, one line per tool call and a short excerpt of each tool result. Thinking blocks,
attachments and bookkeeping records are left out. The log is the durable record of the run
(scriptorium's Lectern/<project>/tasks/logs/) and the raw input of the curation chain, which
reads it through slice_log.py.

The cursor moves after the append, so a crash between the two logs a part twice, never
zero times. Nothing is judged here: a small part is appended like any other.
"""
import json
import sys
from pathlib import Path

RESULT_CAP = 600
CALL_CAP = 200


def clip(s: str, n: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[:n] + "..."


def blocks(content):
    return [{"type": "text", "text": content}] if isinstance(content, str) else (content or [])


def render(rec: dict) -> list[str]:
    if rec.get("isSidechain") or rec.get("type") not in ("user", "assistant"):
        return []
    who = "USER" if rec["type"] == "user" else "ASSISTANT"
    out = []
    for b in blocks(rec.get("message", {}).get("content")):
        kind = b.get("type")
        if kind == "text" and b.get("text", "").strip():
            if b["text"].startswith("Base directory for this skill"):
                continue  # a skill's own instructions, injected as a user turn
            out.append(f"{who}: {b['text'].strip()}")
        elif kind == "tool_use":
            out.append(f"CALL {b.get('name')}: {clip(json.dumps(b.get('input', {})), CALL_CAP)}")
        elif kind == "tool_result":
            c = b.get("content")
            text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in (c or []) if isinstance(x, dict))
            out.append(f"RESULT: {clip(text, RESULT_CAP)}")
    return out


def main(transcript: str, cursor_file: str, log_file: str) -> int:
    cursor = Path(cursor_file)
    start = int(cursor.read_text() or 0) if cursor.exists() else 0
    with open(transcript, "rb") as f:
        f.seek(start)
        data = f.read()
    end = data.rfind(b"\n") + 1  # a half-written last line waits for the next drain
    lines = []
    for raw in data[:end].splitlines():
        try:
            lines += render(json.loads(raw))
        except ValueError:
            continue
    if lines:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a") as f:
            f.write("\n".join(lines) + "\n")
    cursor.write_text(str(start + end))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: drain_transcript.py <transcript.jsonl> <cursor_file> <log_file>")
    sys.exit(main(*sys.argv[1:]))
