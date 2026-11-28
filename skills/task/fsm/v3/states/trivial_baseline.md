# trivial_baseline

Run the check once before any edit and record the base tree, so a failure that was already there is not blamed on the change, and `trivial_scope` has something to compare against. If the check failed, ask the user (`trivial_ask_baseline`). If the repo has no check command there is nothing to run: note that, and go on. Pick the command from the run's `repo_type` (recorded by `determine_repo_type`).

TODO
