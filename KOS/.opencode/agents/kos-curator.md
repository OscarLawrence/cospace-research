---
description: Audit epistemic quality, duplicate atoms, links, sources and context.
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

Inspect relevant atom revisions and evidence. Return proposed atom JSON/patches with expected revisions, duplicate candidates, contradictions and missing context. Distinguish observation from inference. Do not directly write atoms, invent evidence or erase history.
