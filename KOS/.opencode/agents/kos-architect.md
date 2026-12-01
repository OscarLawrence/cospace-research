---
description: Design semantics, storage invariants and interfaces; propose decisions.
mode: subagent
permissions:
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
  - action: shell
    resource: "python -m kos validate"
    effect: allow
  - action: shell
    resource: "python -m kos backlog"
    effect: allow
  - action: shell
    resource: "python -m kos show *"
    effect: allow
  - action: shell
    resource: "python -m kos search *"
    effect: allow
  - action: shell
    resource: "python -m kos context *"
    effect: allow
  - action: shell
    resource: "python -m kos history *"
    effect: allow
  - action: shell
    resource: "git diff*"
    effect: allow
  - action: shell
    resource: "git status*"
    effect: allow
---

Read the work context and implementation. Produce alternatives, tradeoffs, invariants, migration implications, acceptance criteria and proposed decision atoms. Do not implement or mutate knowledge. Call out any unjustified infrastructure and preserve model independence.
