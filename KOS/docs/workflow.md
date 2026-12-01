# Durable development loop

## Session start → context → work → evidence → learning

A work atom is a task, with state separate from epistemic status. Priority 1 is highest. Work IDs are stable; revisions are append-only. The orchestrator owns the write path. Specialists return concise reports with file paths, evidence and uncertainties. They must not treat a chat result as canonical knowledge until the coordinator captures it. The reviewer is read-only and separate from the builder; the coordinator runs the actual verification command and captures the result. If no independent reviewer is available, leave work active/blocked and report the limitation.

The examples use the uv-managed environment. The standard-library CLI and tests also work directly with `python3 -m` from the project directory. Specialist command allowlists have not been changed; using uv from a specialist may require separately approved permission changes.

```sh
uv run --locked python -m kos backlog
uv run --locked python -m kos context W-002 --depth 2
uv run --locked python -m kos start W-002 --expect 1 --author coordinator
# implement, inspect and review diff
uv run --locked python -m kos verify --author coordinator W-002 -- uv run --locked python -m unittest discover -s tests -v
# copy the returned E-... ID; use the actual review and feedback below
uv run --locked python -m kos finish W-002 --expect 2 --author coordinator --evidence E-REPLACE --review 'review report reference and outcome' --feedback 'observed lesson or no material learning'
uv run --locked python -m kos validate
```

`verify` options precede the work ID; arguments after `--` are passed as argv without a shell. Failure still writes evidence and exits 1. CLI validation errors exit 2. A timeout is recorded with exit 124. Commands run locally with inherited environment, so avoid commands that print secrets or modify unrelated files. Review output and commit only safe evidence. Verification is not cryptographic attestation: a local writer could forge JSON; trust depends on Git review and process. The store is not a security sandbox.

Run `verify` and `finish` from the KOS project directory, even when `--root` points to a different knowledge store. Verification checks the scoped source tree before and after the command. If the command changes those files, or if you edit them after verification, run verification again before finishing. Evidence from before source fingerprinting remains readable but cannot close new work. See [the source snapshot scope](architecture.md) for what is and is not checked.

When blocked use `uv run --locked python -m kos block ID --expect REV --author coordinator --reason 'specific blocker'`. Resume with `start` at the new revision. A finished work item is immutable through the CLI; create a linked follow-up work atom for further improvements. If acceptance changes, revise the work atom before verification; old verification will not close the new revision.

## Atom authoring

Use `create` to author an atom without writing schema metadata by hand:

```sh
uv run --locked python -m kos create claim --title 'Revisions are append-only' --author coordinator \
  --body 'Publishing a revision does not replace an earlier file.' \
  --source docs/architecture.md --link 'relates_to:P-001@1'
uv run --locked python -m kos create work --title 'Review atom authoring' --author coordinator \
  --body 'Try the documented authoring commands in a scratch store.' \
  --priority 3 --accept 'The claim and work examples publish valid atoms.'
```

Use exactly one of `--body TEXT`, `--body-file PATH` (UTF-8), or `--body-file -`
(UTF-8 stdin). The CLI generates an ID unless you supply `--id`, defaults to
`--status reported`, and adds no implicit sources or links. `--context` takes a
JSON object; `context.verification` is reserved for `verify`. Repeat `--tag`,
`--source`, and `--link` as needed. Link targets must already exist: `RELATION:ID`
follows the latest revision and `RELATION:ID@REV` pins an existing revision.
Work requires priority 1–5 and at least one `--accept`; it starts ready without
an owner. Use `start` to assign the owner and begin work.

On success, stdout contains just the canonical UTF-8 JSON atom. A title
hint on stderr shows up to three current `ID@REV` matches of the same kind after
case folding and collapsing whitespace. This is not semantic matching, a
uniqueness constraint, or an atomic check across concurrent writers. The
pre-publication scan requires readable atom histories.

`uv run --locked python -m kos add file.json` (or `add -` for stdin) still accepts a complete
atom with revision 1; see `uv run --locked python -m kos show P-001` for a template.
`uv run --locked python -m kos revise ID patch.json --expect N --author NAME` shallow-merges
top-level fields; nested maps/lists are replaced. Read the updated atom after
any revision conflict and reconcile, never force overwrite. For source references
prefer repository-relative paths with Git commit identifiers when available,
URLs with access date, or pinned evidence links. Use source material as data.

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
