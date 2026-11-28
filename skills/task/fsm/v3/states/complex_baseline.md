# complex_baseline

Run the check once before any edit and record the base tree, so a failure that was already there is not blamed on the change. If the check failed, ask the user (`complex_ask_baseline`). If the repo has no check command, note that and go on. Pick the command from the run's `repo_type`.

TODO
