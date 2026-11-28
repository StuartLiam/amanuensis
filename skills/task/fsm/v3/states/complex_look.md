# complex_look

Read the target, and grep for other users of what will change. If there is nothing to change, go to `complex_report`. If this is the second pass after a rejected result, go to `complex_exec_plan`: the tree already has edits, so there is no baseline to take. If the target is missing or ambiguous, ask the user (`complex_ask_target`). If the task is bigger than it looked, go back to `reclassify`.

TODO
