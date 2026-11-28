---
description: Machine skill (M-prefix — called from other skills' /task orchestration, not typed directly). Scores this run's request 0-4 (trivial/simple/routine/complex/open-complex) and reports the level. Invoked by the `classify` and `reclassify` states.
---

M-prefix means this skill exists to be called *from* `task/SKILL.md`'s own
orchestration, not something a user types directly. It is not a state of its
own. The `classify` and `reclassify` states of `fsm/v3/state_machine_v3.jsonl` call it.

## What this scores

Not the code. Not whether any given file or pattern is complicated. The
*request* — the shape of the decision the run itself now has to make, judged
from the user's request plus whatever a quick `Read`/`Glob`/`Bash` look
confirms. On a reclassify, also from what the branch found, which the first
estimate did not have. A request can be textual, structural, or creative; the scale
applies the same way regardless of whether the eventual work is code.

| Level | Label | Description |
|---|---|---|
| 0 | trivial | One obvious change, one obvious place, no decision to make (a typo, a rename, a config value). |
| 1 | simple | Small, self-contained change. One clear approach, a handful of lines or one file, nothing to weigh. |
| 2 | routine | A shape this codebase has already done before — extend an existing pattern, wire up another instance of something that exists. Touches more than one file/call site, but the approach isn't in question. |
| 3 | complex | A real unit of work with multiple interacting parts, but the ladder resolves it — once thought through, there is a best approach, even if it takes some doing to find. |
| 4 | open-complex | The request is valid, but the solution space itself is open: several plausible approaches with no clear winner, no close precedent to reuse, or a chain of intermediary decisions where an early choice reshapes the later ones. Can be code or creative work — the mark isn't "this code meets some criteria," it's that the *request* has real, non-obvious forks in it. |

Levels 0-3 are usually obvious within a sentence or two of thinking about
it. Reach for 4 deliberately, not by default — most requests, even sizeable
ones, resolve to a best approach once you actually think it through (that's
level 3). Level 4 is for when they don't: you can articulate more than one
reasonable path and can't yet say which is right, or the first real decision
gates several more you can't see past yet.

## Steps

- Read the request back from the run's origin. On a reclassify, read what the branch found: the state that sent the run back and the node it named in `--because`.
  Nothing here should require a fresh sweep of the repo. If it does, look once, then judge.
- Pick one level, 0-4, using the table above. Report it back in one line:
  `complexity: <n> (<label>) -- <one-line reason>`.
- Move to `class_<n>` with `transition.py`.
