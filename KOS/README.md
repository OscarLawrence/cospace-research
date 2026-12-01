# Knowledge Operating System (KOS)

**A self-hosting, local-first knowledge kernel and agent development workflow.** This is a runnable v0.1 scaffold, not a finished platform. KOS is its own first customer: the roadmap, architecture decisions, implementation requirements, evidence and lessons live in its own knowledge store.

## Quick start

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/) and Git; optional Make. The kernel has no runtime dependencies outside the standard library. OpenCode V2 and a configured model provider are required only for the agent workflow.

```sh
uv sync --locked
uv run --locked python -m kos validate
uv run --locked python -m unittest discover -s tests -v
uv run --locked python -m kos backlog
uv run --locked python -m kos context W-002 --depth 2
```

`make check-uv` runs the tests and validation through uv. For an offline environment with the required interpreter and build dependencies already available, use `make check-uv UV_FLAGS="--offline --no-python-downloads"`; a clean offline sync can fail when build dependencies are not cached. `UV` can select an alternate uv executable, and uv failures are not silently bypassed. The portable `make check` (also used by CI, which does not check the uv workflow) runs `test-python` and `validate-python` using `PYTHON` (default `python3`). No project installation is needed for the portable CLI: run `python3 -m kos validate`, `python3 -m unittest discover -s tests -v`, and `python3 -m kos backlog` from this directory.

Initialize a Git repository if needed (`git init`), inspect files, then create an initial commit when ready. Run `opencode` from this directory, select `kos-coordinator` if it is not already selected, and enter `/kos-next`. Choose a model/provider in your own OpenCode settings; none is pinned here. This project targets the V2 agent and permissions configuration documented at https://opencode.ai/docs/agents/ and https://opencode.ai/docs/commands/. If using V1, migrate configuration before use. The CLI works independently of OpenCode. A bounded live OpenCode workflow and discovery have been observed; this does not establish full command or permission-enforcement coverage.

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

The knowledge-store backlog is the roadmap, not a separate TODO list. Run `uv run --locked python -m kos backlog` to find current work and retrieve its context before starting. See [workflow](docs/workflow.md) and [architecture](docs/architecture.md) for precise contracts and limitations. No license is asserted; choose a project license before distribution.
