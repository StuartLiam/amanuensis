# Prefer Grep/Glob over Read

Look things up with Grep or Glob, not by Read-ing whole files. When you do Read, pass `offset`/`limit` to pull only the range you need.

A whole-file Read (neither `offset` nor `limit`) of any text file over 250 lines is **forbidden** and denied by a PreToolUse hook (`hooks/guards/full_read_guard.sh`). This holds even right before an edit — Grep to the section you're changing and Read that slice. Files at or under 250 lines still read whole. "I need the whole file to understand it" is not an exception.
