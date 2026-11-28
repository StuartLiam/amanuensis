# trivial_lint

Run the repo's linter on the changed files, if the repo has one. Fix only what the change introduced. If it edited a file, go back to `trivial_check`, since the check is stale. This is a re-check, not a retry, so it does not count toward `max_visits`. Pick the command from the run's `repo_type` (recorded by `determine_repo_type`).

TODO
