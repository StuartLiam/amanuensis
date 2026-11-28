---
name: plan
description: Plans a change as a written design doc, then has fresh zero-context reviewers read it cold and report where they trip before any code is written (the Elephant-Goldfish Model, google/elephant-goldfish-model). Use when the user says "/plan <description>" or asks for a plan, design or spec for a feature that needs design decisions. Not for small, clear fixes.
---

Governed by `NORTH_STAR.md` at the plugin root, same as everything else in this repo. If anything below ever seems to drift from it, `NORTH_STAR.md` wins.

The user has invoked `/plan`. Argument (what to plan; if empty, ask):

$ARGUMENTS

This wraps the Elephant-Goldfish Model (EGM), Apache 2.0, published by Google at https://github.com/google/elephant-goldfish-model ("not an officially supported Google product"; the ideas come from Dave Rensin's essay linked in its README).

## Who does what

You are the **Elephant**. You hold the conversation and the project context. You do the thinking. You run the experiments. You take the measurements. You write the plan.

**Goldfish** are fresh subagents with no conversation history. They are naive on purpose. They stand in for the person who builds from the doc with no context. Their one job is to trip. Whatever the doc fails to say, they get wrong or cannot follow. That is the signal.

A Goldfish is not an investigator. It does not run code. It does not measure anything. It does not re-derive your numbers. It does not check whether your science is right. It reads the doc. It reports where it got lost, guessed, or found two readings. A reviewer that investigates has stopped being a Goldfish. It also gets slow and long.

The user makes the trade-offs and approves.

## When not to use it

A small, obvious fix needs no design doc. Say so and just do it, or hand it to `/task` if it is a tracked unit of work. Design plus review costs real model quota.

## Steps

1. **Brainstorm and measure first.** Pin down the goal, the constraints and the two or three real alternatives. If the design rests on a number, get the number now. Run the experiment yourself. Do not draft a plan around a guess. Ask the user only about trade-offs that are theirs to make. Write the result as a short concept brief.
2. **Draft** a design doc at `docs/designs/<slug>.md` (project root; create the folder if missing), section by section, checking in with the user as you go. It must stand alone: a reader with no chat history can implement from it. Every number the design relies on carries its source and the command that made it. Put the design (what and why, no code-level detail) first, then a section headed `## Implementation Plan` (files, steps, verification), so the two can be reviewed separately.
3. **Read it cold with Goldfish.** Spawn fresh subagents with the Agent tool (`general-purpose`, or `Explore` for read-only checks). Each gets only two things: the path to the design doc and one lens. Do not hand over source files, and tell them not to open any. They read the design doc only. Pass nothing from the conversation. Do not tell them what you found. Do not ask them to run, measure, or experiment.
   - **Comprehension** (always): paraphrase the doc back in your own words, then list what you could not paraphrase or had to guess.
   - **Implementation readiness** (always, on `## Implementation Plan` only): from the doc alone, could you build this without asking a question? Are the files, functions and commands it names specific enough to act on? Do not check them against the code.
   - **Zoom out** (opt-in, only if the user asks for it): is the altitude right, is the structure sound, is anything missing at the top level?
   - **Critic** (opt-in, only if the user asks for it): unstated assumptions, blind spots, internal contradictions in the doc. From the doc alone. Do not verify claims against the code or data.

   Each report is short. Keep it to about 40 lines. List each finding once, tagged 🔴 Blocker, 🟡 Major or 🟢 Nit. Give detail for Blockers and Majors. Give each Nit one line. No recap of the doc beyond what the lens asks. Write it to a file next to the doc. Give only the path back in chat.

   **If no subagent can be started, stop and tell the user.** Reviewing in your own context is not a Goldfish review.
4. **Resolve.** Go through the findings yourself and classify each as PROPOSE FIX or CONTEST (with the reason). If a finding needs data, you get the data. Present one short list to the user. Apply only what they approve. Run one review round, no re-runs. Whatever is left after that is recorded in the doc as an accepted trade-off.
5. **Hand off.** The approved doc is the plan. Implement from it (or via `/task`), and if the result is wildly off, fix the doc and redo, not the code.

## Rules

- Goldfish are cold readers. Do not give them transcripts, results, or hints. Do not ask them to experiment.
- Experiments and measurements belong to the Elephant, and happen before the draft.
- Reviewers are read-only. They never edit the doc. Only the Elephant does, after the user approves.
- Goldfish get the design doc path and nothing else: no source files, no other paths.
- External links in the doc go to a reviewer only if the user approves them.
- The review will produce more than is useful. Take what is relevant and drop the rest. Findings that repeat across lenses count once.
- AI review does not replace tests or human code review.

## Using the real plugin instead

If the EGM plugin is installed (`claude plugin marketplace add google/elephant-goldfish-model`, then `claude plugin install egm@egm`), prefer its skills over the inline steps above: `/egm:egm-brainstorm`, `/egm:egm-draft`, `/egm:egm-review` (five stages, 🔴/🟡/🟢 reports), `/egm:egm-resolve`, `/egm:egm-drift-report`. Do not install it without the user's say-so. This skill is the fallback and the place for amanuensis-specific conventions.
