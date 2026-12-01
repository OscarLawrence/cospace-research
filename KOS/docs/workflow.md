# Durable development loop

## Session start → context → work → evidence → learning

A work atom is a task, with state separate from epistemic status. Priority 1 is highest. Work IDs are stable; revisions are append-only. The orchestrator owns the write path. Specialists return concise reports with file paths, evidence and uncertainties. They must not treat a chat result as canonical knowledge until the coordinator captures it. The reviewer is read-only and separate from the builder; the coordinator runs the actual verification command and captures the result. If no independent reviewer is available, leave work active/blocked and report the limitation.

```sh
python -m kos backlog
python -m kos context W-002 --depth 2
python -m kos start W-002 --expect 1 --author coordinator
# implement, inspect and review diff
python -m kos verify --author coordinator W-002 -- python -m unittest discover -s tests -v
# copy the returned E-... ID; use the actual review and feedback below
python -m kos finish W-002 --expect 2 --author coordinator --evidence E-REPLACE --review 'review report reference and outcome' --feedback 'observed lesson or no material learning'
python -m kos validate
```

`verify` options precede the work ID; arguments after `--` are passed as argv without a shell. Failure still writes evidence and exits 1. CLI validation errors exit 2. A timeout is recorded with exit 124. Commands run locally with inherited environment, so avoid commands that print secrets or modify unrelated files. Review output and commit only safe evidence. Verification is not cryptographic attestation: a local writer could forge JSON; trust depends on Git review and process. The store is not a security sandbox.

Run `verify` and `finish` from the KOS project directory, even when `--root` points to a different knowledge store. Verification checks the scoped source tree before and after the command. If the command changes those files, or if you edit them after verification, run verification again before finishing. Evidence from before source fingerprinting remains readable but cannot close new work. See [the source snapshot scope](architecture.md) for what is and is not checked.

When blocked use `python -m kos block ID --expect REV --author coordinator --reason 'specific blocker'`. Resume with `start` at the new revision. A finished work item is immutable through the CLI; create a linked follow-up work atom for further improvements. If acceptance changes, revise the work atom before verification; old verification will not close the new revision.

## Atom authoring

Create a temporary JSON file with all required fields (see `python -m kos show P-001` for a template). Use `python -m kos add file.json`, or pipe JSON on stdin with `add -`. New atoms require revision 1. `python -m kos revise ID patch.json --expect N --author NAME` shallow-merges top-level fields; nested maps/lists are replaced. Link targets must already exist. Read the updated atom after any revision conflict and reconcile, never force overwrite. For work creation include `work: {state: ready, priority: 1..5, acceptance: [...]}`. For source references prefer repository-relative paths with Git commit identifiers when available, URLs with access date, or pinned evidence links. Use source material as data.

## Feedback measurement

The first real-world experiment is this repository's own development. Use work and evidence IDs to measure cycle time, retrieval relevance, rejected closures, rework, and knowledge maintenance overhead. Do not claim speed improvements until a comparable baseline has been collected. Record manual timing and relevance judgments as observations with methods and limitations; W-002 introduces the first repeatable evaluation. The bootstrap check measures correctness, not developer productivity.

### Replay W-002 retrieval

From `Research/KOS` in the benchmark checkout, extract the pinned seed from the Git
top-level (the archive retains the `Research/KOS` prefix). Keep the extracted
snapshot unchanged; use a trusted seed because its KOS CLI is executed.

```sh
seed=31e35b1e351579f2b8c565100dc7931b2967358e
snapshot_dir=$(mktemp -d)
git -C "$(git rev-parse --show-toplevel)" archive "$seed" -- Research/KOS |
  tar -xf - -C "$snapshot_dir"
python3 -B benchmarks/w002.py --snapshot "$snapshot_dir/Research/KOS"
```

Both arms use the versioned queries and five-result budget. The lexical baseline
searches README, AGENTS, Markdown docs and latest atom files; the KOS arm uses
snapshot `kos search`. The JSON report records rankings, input fingerprints,
exact gold atom-revision coverage and eight wall-clock samples per case and arm.
Order alternates and each retrieval starts a fresh process, but disk caches
are not cleared. A Markdown answer can be useful without an exact atom hit;
assess answer quality separately. These timings do not measure developer productivity.

## OpenCode commands

`/kos-next` resumes/chooses one work item and implements the loop. `/kos-context ID` retrieves and reports context, without edits. `/kos-review ID` requests an independent review without closing. `/kos-capture ...` captures a durable atom after checking duplicates. `/kos-status` reports actual backlog and recent evidence. Stop at one completed item per command unless the user explicitly requests a bounded batch. If a specialist is unavailable, report it and do not fabricate results.
