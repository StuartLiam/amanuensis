# Review: task-graph-schema-proposal.md implementation (run 008)

Follow-up competency review of the task graph run 008 produced (archived at
`assets/tasks/archive/graphs/task-graph-schema-proposal-implementation.json`).
Structural checks (`check_complete.py --kind questions/code/depth`) were
already clean. This is a content review: do the questions and answers
actually hold up. Five real issues found. This doc records each, the fix,
then the fixes are applied to both the archived graph and the live skill
files.

> **Dated record — F4 is superseded.** This is what was true at review time,
> not a live spec, and it is not kept in sync. F4 and its fix argue about how
> `shallow_questions` should count a `topic` group. A later run deleted the
> whole mechanism: `shallow_questions()` and `--kind depth` are gone from
> `check_complete.py`, Invariant 10 is gone from `step_order_guard.sh`, and
> `M-task-question/SKILL.md` now frames the five angles as a thinking prompt
> with no count behind it. Nothing replaced the gate. F4's underlying
> complaint — that a count check passes 5 shallow questions as easily as 5
> real ones — is exactly why it was deleted rather than redesigned. F1, F2,
> F3 and F5 still stand.

## Findings

**F1. Factual misattribution.** `a-depends-on-should`/`a-depends-on-why`
(the answers to `q-depends-on-should`/`q-depends-on-why`) say "**this run**
already hit a real case of it directly." Wrong — that case is the Bridge
run the proposal doc cites (`bridge-3d-graph-tether-repulse`), not run 008
itself.

**F2. Answer promises an unimplemented capability.** `a-depends-on-advantage`
claims "Planning's reinforcement check can flag a dependent answer that may
need rechecking." `M-task-planning/SKILL.md` was only updated to consume
`constraint` and `supersedes` (Executing steps 7). `depends_on` got a schema
entry and nothing reads it — the claim is aspirational, not built.

**F3. Wrong mechanism described.** `a-followup-how` says "note.py new gains
a **flag** to skip its automatic belongs_to edge." What was actually built
is `task_id` becoming an optional *positional* argument (`nargs="?"`), not
a flag.

**F4. The recorded risk isn't the real one.** `a-eqd-issue` warns the depth
hook "could needlessly block a genuinely trivial single-fact question" —
already exempted by `len(questions) <= 1`, not a live risk. The actual gap:
`shallow_questions` and `M-task-question/SKILL.md`'s wording don't
distinguish "a multi-angle item worth 5 questions" from "a second, unrelated,
genuinely simple question" — a brief with two independent simple asks gets
forced through the 5-per-topic rule for both, or blocked outright.
`a-eqd-advantage` ("stops reverting to bundled questions by default") also
overclaims: it's a structural count check, so 5 shallow questions pass as
easily as 5 real ones.

**F5. Minor edge-shape inconsistency.** `atomicity.py`'s explain used
`--about a-eqd-how`, a `code → information` edge. `task/SKILL.md` documents
`about` from `code` as targeting `question`/`solution`. Harmless
functionally (nothing validates edge-target types anywhere in this schema
by design), just inconsistent with the documented shape.

## Fixes

**Fix F1/F2 (depends_on).** Correct the two answer texts to attribute the
real case to the Bridge run. Add real wiring to `M-task-planning/SKILL.md`:
when reusing or revising a solution, also check the overarching graph for
`depends_on` edges pointing at its promoted question, and flag those
dependents for re-verification — matching what `a-depends-on-advantage`
already claims, so the claim becomes true instead of being watered down.

**Fix F3 (followup).** Correct `a-followup-how`'s text to describe the
actual mechanism.

**Fix F4 (question depth).** Redesign `shallow_questions`: a question with
no `topic` attr is always exempt (it's a plain, standalone ask), not
flagged. Only an *actual* topic group with fewer than 5 members is shallow.
This removes the `len(questions) <= 1` special case entirely (a topic-less
brief of any size is naturally fine) and fixes the real gap — two unrelated
simple questions just both go untagged. Update `check_complete.py`,
`step_order_guard.sh`'s deny message, `test_check_complete.py`, and
`M-task-question/SKILL.md`'s wording to say a `topic` is only for an item
that's itself a substantive decision, not a blanket rule for "more than one
question in the brief." Correct `a-eqd-issue` to name the risk this fix
doesn't close: a question that should get full treatment can dodge the
check by simply never being tagged. Correct `a-eqd-advantage` to the
narrower, true claim (stops *collapsing* a multi-item brief into one
question; doesn't guarantee depth quality — that's `a-eqd-issue`'s job to
say, not this node's).

**Fix F5 (edge shape).** Replace the `atomicity.py --about a-eqd-how` edge
with `atomicity.py --about q-eqd-how`, matching the documented `code →
question` shape.
