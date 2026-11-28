# complex_docs

Check whether the change makes any documentation stale (SKILL.md, CLAUDE.md, `resources/` INDEX.md, docstrings). Update it only if needed. If it edited a file, go back to `complex_check`, since the check is stale. This is a re-check, not a retry, so it does not count toward `max_visits`.

TODO
