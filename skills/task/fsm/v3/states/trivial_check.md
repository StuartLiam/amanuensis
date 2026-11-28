# trivial_check

Run the check that proves the change. If it fails and the goal holds, go back to `trivial_do`. If the goal was wrong, go back to `trivial_frame`. If the task is not trivial, go back to `reclassify`. If the repo has no check command, verify by hand (read the result, run the changed code once) and record that the check was manual, so the report says so. Pick the command from the run's `repo_type` (recorded by `determine_repo_type`).

TODO
