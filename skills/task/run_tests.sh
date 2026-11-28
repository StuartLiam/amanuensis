#!/usr/bin/env bash
# Runs every test script under skills/task plus the task hooks' test. Each test is a
# standalone script that prints `ok` and exits 0 (not unittest or pytest), so
# `python -m unittest discover` cannot find them. Exit 1 if any failed.
cd "$(dirname "$0")" || exit 2
fail=0
for t in $(find . -name 'test_*.py' | sort) ../../hooks/task/test_hooks.py ../../hooks/task/test_perms.py ../test_skill_refs.py; do
  if out=$(python3 "$t" 2>&1); then
    printf 'ok    %s\n' "$t"
  else
    fail=1
    printf 'FAIL  %s\n%s\n' "$t" "$(tail -8 <<<"$out")"
  fi
done
exit $fail
