# amanuensis

A Claude Code plugin that makes an AI coding agent follow a process instead of improvising one.

LLM agents are good at individual steps and unreliable at sequencing them: they skip planning, edit before they understand the code, or declare success without running tests. Prompting alone does not fix this. amanuensis moves the process out of the prompt and into **hooks that the agent cannot bypass**: a work request becomes a run through an explicit state machine, each state allows only certain tools, and leaving a state that needs a human requires a recorded human answer.

<!-- TODO: add a GIF of a /task run, ideally showing a tool call being denied in a state that doesn't allow it. -->

## Features

- **`/task`: a hook-enforced state machine.** A run starts by classifying the repository and sizing the request (trivial, simple, complex), then follows that size's branch: plan, user approval, then step-and-verify loops. The machine is 96 states defined as data (`skills/task/fsm/v3/state_machine_v3.jsonl`), each with its own instruction file and list of allowed tools.
- **Enforcement, not suggestion.**
  - A `PreToolUse` hook denies any tool the current state does not allow, including shell commands that look like file writes in a read-only state.
  - State changes only happen through `transition.py`, which requires a real edge in the machine, a reason when reopening an earlier state, and a recorded answer to leave a human-approval state. A third entry into the same state routes the run to `blocked` instead of looping.
- **Background knowledge curation.** After each state change, a three-agent pipeline runs headless: a parser splits the transcript into atomic facts, a curator decides what is worth keeping and finds cited evidence, and a keeper (the only agent allowed to write) records it in the run's knowledge graph. Failures are recorded as nodes, never dropped silently.
- **General guardrails**, useful outside `/task`:
  - git is restricted to read-only subcommands.
  - Whole-file reads of files over 250 lines are denied, which pushes the agent to search and read ranges and saves tokens.
  - Exploration subagents are capped at 10 tool calls.
- **Other skills:** `/plan` writes a design doc and has fresh zero-context reviewers read it cold before any code is written. `/dossier` records per-folder notes in a hook-enforced `resources/` structure.

## How a `/task` run is enforced

```mermaid
flowchart TD
    U[User: /task ...] --> S[Scaffold run graph]
    S --> ST[Current state]
    ST --> TC{Agent tool call}
    TC -->|PreToolUse hook| G{Allowed in<br/>this state?}
    G -->|no| D[Denied with reason]
    G -->|yes| RUN[Tool runs]
    RUN --> TR[transition.py]
    TR -->|valid edge + approvals| ST2[Next state]
    TR -->|PostToolUse hook| CC[Curation chain<br/>parser, curator, keeper]
    CC --> KG[(Run knowledge graph)]
```

## Install

```sh
git clone https://github.com/StuartLiam/amanuensis.git
```

In Claude Code:

```
/plugin marketplace add /path/to/amanuensis
/plugin install amanuensis@amanuensis-local
```

Requirements: Claude Code, Python 3, Bash, and `jq`. `/task` stores run graphs in a separate data directory, set with `SCRIPTORIUM_ROOT`. Treatise and Atelier lookups are optional and skipped when not installed.

## Tests

```sh
bash skills/task/run_tests.sh
```

This covers the state machine definition, transitions, run-graph scaffolding, hook behavior and tool permissions per state.

## Layout

| Path | Contents |
|---|---|
| `skills/task/fsm/` | State machine (JSONL), per-state instructions, `transition.py`, runtime |
| `skills/` | `task`, `plan`, `dossier` and the `M-` helper skills other skills call |
| `hooks/task/` | Tool gating, transition guard, approval stamping, curation trigger |
| `hooks/guards/` | git read-only, large-file read, index and graph access guards |
| `agents/` | `graph-info-parser`, `graph-curator`, `graph-keeper` |
| `Lessons/` | Working rules learned while building it (token efficiency, terminology) |

## License

<!-- TODO: choose a license (MIT or Apache-2.0 are typical for a plugin) and add a LICENSE file. -->
