# trivial_frame

State what done means in one sentence, and name the files the change will touch. The check states are judged against it. If the request is ambiguous, ask the user (`trivial_ask_target`). If the task is not trivial, go back to `reclassify`. Only `trivial_do`, `trivial_docs` and `trivial_lint` may edit, and only the files named here.

TODO
