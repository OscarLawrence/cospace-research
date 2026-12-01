# Knowledge Operating System (KOS)

**A self-hosting, local-first knowledge kernel and agent development workflow.** This is a runnable v0.1 scaffold, not a finished platform. KOS is its own first customer: the roadmap, architecture decisions, implementation requirements, evidence and lessons live in its own knowledge store.

## Quick start

Requirements: Python 3.11+ and Git; optional Make. No pip dependencies for the kernel. OpenCode V2 and a configured model provider are required only for the agent workflow.

```sh
python -m kos validate
python -m unittest discover -s tests -v
python -m kos backlog
python -m kos context W-002 --depth 2
```

Initialize a Git repository if needed (`git init`), inspect files, then create an initial commit when ready. Run `opencode` from this directory, select `kos-coordinator` if it is not already selected, and enter `/kos-next`. Choose a model/provider in your own OpenCode settings; none is pinned here. This project targets the V2 agent and permissions configuration documented at https://opencode.ai/docs/agents/ and https://opencode.ai/docs/commands/. If using V1, migrate configuration before use. The CLI works independently of OpenCode. OpenCode is not installed in the scaffold creation environment; live agent execution is not yet verified.

### Agent team

| Agent | Role |
|---|---|
| kos-coordinator | Primary owner, task selection, integration, knowledge writes, evidence and closure |
| kos-architect | Semantic design and decisions |
| kos-builder | Scoped implementation and tests |
| kos-reviewer | Independent read-only review |
| kos-curator | Epistemic quality and context |
| kos-evaluator | Dogfooding metrics and evaluation |
| kos-researcher | External standards and provenance |

Specialists inherit the selected model by default. Shell mutations require approval under project config; knowledge revisions are written through the CLI. This is a cooperative agent workflow, not a secure sandbox or autonomous daemon.

### Repository layout

```
AGENTS.md                persistent operating contract
opencode.json            V2 project configuration
.opencode/agents/        specialist prompts and permissions
.opencode/commands/      reusable slash commands
.opencode/skills/        reusable KOS workflow skill
kos/                     kernel + JSON CLI
knowledge/atoms/         canonical, versioned project knowledge
docs/                    architecture and workflow reference
tests/                   executable regression checks
.github/workflows/       CI for tests and validation
```

### Next steps

The seeded backlog is the roadmap, not a separate TODO list. Start with `W-002` (measure session resumption and retrieval usefulness), then strengthen the verification binding and add capabilities based on evidence. See [workflow](docs/workflow.md) and [architecture](docs/architecture.md) for precise contracts and limitations. No license is asserted; choose a project license before distribution.
