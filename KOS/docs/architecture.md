# Architecture v0.1

The semantic kernel separates durable meaning from intelligence and agency. The Python package contains the canonical validation, revision and graph retrieval API; the CLI is the first adapter for human and AI consumers. Git provides review, transport and audit history. JSON atom files are canonical; indexes, generated docs, vectors and other views should be rebuildable. No hosted model, external service, embedding dependency, or server is required.

## Data layout
`knowledge/atoms/<stable-id>/<8-digit-revision>.json`. Required fields: schema_version, id, revision, kind, title, body, author, recorded_at (offset-aware), status, context (object), tags, sources, links. Work atoms also have `work`. Links have type, target, optional revision. Unpinned references intentionally follow the latest version; pinned references resolve a particular version. Graph retrieval includes outgoing links and incoming links from current atoms, bounded by depth and node limit. It does not infer logical truth. Search is deterministic lexical matching and is not semantic embedding search.

Epistemic status and work lifecycle are independent. `verified` is a declaration requiring a source or derivation, not an automated proof. Closure requires a pinned passing evidence atom for the immediately previous work revision, a review reference and a feedback statement.

## Relationship qualifiers and validity

A link can carry an optional nonempty `qualifiers` object on its source atom revision. The only fields inside it are `sources` (a list of nonblank citation strings, not proof), `context` (a JSON object), and `validity` (a nonempty object containing `from`, `until`, or both). For example, an entry in an atom's `links` array:

```json
{
  "type": "supports",
  "target": "P-001",
  "revision": 1,
  "qualifiers": {
    "sources": ["reports/field-notes.md#observation-4"],
    "context": {"site": "north"},
    "validity": {
      "from": "2026-03-01T09:00:00+01:00",
      "until": "2026-04-01T08:00:00Z"
    }
  }
}
```

Use `python3 -m kos add atom.json` or `python3 -m kos revise ID patch.json --expect N --author NAME` to author qualifiers as JSON. A revise patch replaces the whole `links` array when provided. `create --link` remains shorthand for unqualified links. Separate assertions can share endpoints; they remain separate entries even though context results deduplicate atom revisions.

```sh
python3 -m kos context P-001 --revision 1 --at 2026-03-15T08:00:00Z --depth 2
```

`--revision` selects the starting atom revision (default: latest). Outgoing links are taken from each visited revision, while incoming links come only from current source revisions. In both directions a pinned link matches only its exact target revision and a floating link matches only the latest target revision. In particular, a floating link is no longer an incoming link to historical target revisions.

`--at` filters traversal in both directions, not returned atom payloads. Query times and bounds must use `YYYY-MM-DDTHH:MM:SS`, optionally followed by a decimal point and 1–6 fractional digits, and then `Z` or `±HH:MM`. Comparisons use instants: `from` is inclusive, `until` is exclusive, and omitted endpoints are open. Equal or reversed bounds are invalid. Without `--at` there is no validity filter. Links with no validity remain traversable at any query time, but their validity is unspecified, not known to be timeless. `depends_on`, `evaluates`, and `derives_from` cannot carry validity; reference and workflow checks remain time-independent. Validity is about a relationship claim, not when it was recorded: `--at` is not a historical snapshot of what the store knew.

The schema remains v1: existing seed files and revision history need no migration or rewrite. Legacy KOS v1 readers can include qualifiers in read output but ignore them during traversal; tools that reconstruct links may drop them. Check third-party v1 stores for collisions with the newly reserved `qualifiers` key before adoption. Consumers that cannot safely ignore validity must use a reader that enforces it.

## Verification snapshots

Run `verify` and publish `done` from the KOS project directory (a tree containing regular `kos/__main__.py` and `pyproject.toml`). `--root` selects the knowledge store, not the source directory. Verification records argv, subprocess exit code, output excerpt and hash, and `context.verification.source_snapshot` with `version`, `before`, and `after`. A pre-scan error aborts before running the command. Drift or a post-scan error makes `verify` exit 1 even if the command exited 0; evidence retains the command's exit code and records a snapshot `error` (`after` is `null` on a post-scan error).

For version 2, hash each included file's raw bytes with SHA-256. Sort pairs of (project-relative POSIX path, lowercase file digest) by path and hash their compact JSON array with SHA-256 (ASCII escaping, no spaces or trailing newline). This includes working and untracked files without consulting Git. Recursively scan `kos/`, `tests/`, `benchmarks/`, `docs/`, `.github/`, and `.opencode/` plus the top-level files `Makefile`, `pyproject.toml`, `uv.lock`, `README.md`, `AGENTS.md`, `opencode.json`, and `.gitignore`; nothing else is in scope. Version 1 used the same scope except that it omitted `uv.lock`. Missing top-level entries are allowed except for the required project markers. Reject unexpected types (including symlinks and special files) and scan errors in included paths.

Skip the configured `atoms/` subtree (both the given and resolved path) and entries with these case-sensitive basenames or glob matches at any depth: `.git`, `__pycache__`, `*.py[cod]`, `.venv`, `venv`, `*.egg-info`, `build`, `dist`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox`, `.coverage`, `.coverage.*`, `htmlcov`, `node_modules`. Also skip these case-insensitive basename patterns: `.env`, `.env.*`, `*.env`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `.netrc`, `.npmrc`, `.pypirc`, `credentials.json`, `secrets.json`, `id_rsa`, `id_ed25519`. Skipped entries and their descendants are not read by the source scan. These patterns are not a secret detector; keep other local secrets out of scope and out of command output.

New `done` publications, including via `revise`, require passing evidence with two equal, current-version digests matching a fresh scan. Reverify if a match is missing. Historical validation checks structural links and passing evidence without consulting today's source tree; version 1 and older evidence remains readable but cannot close new work. This is a local check for trusted writers, not cryptographic attestation or reviewer authentication. Scans and publication are not atomic; changes restored between samples, changes outside the scope, environment/dependency changes, and file metadata are not bound.

## Boundaries
- Single local workspace and trusted writers; hard-link publication requires a filesystem supporting hard links. Optimistic revision conflicts protect individual revisions, not multi-atom transactions. Git merges require review and validation.
- Context is extensible JSON; formal ontology, RDF/OWL export, recorded-history queries, access controls, truth maintenance, relationship-as-atom metadata and semantic search are future work. Do not conflate a schema-valid claim with a true claim.
- No HTTP API/UI/MCP server yet. CLI access via OpenCode shell is enough for the first iteration. Add MCP only after actual agent friction justifies it.
- No autonomous scheduler. A human invokes a bounded work cycle. Agent permission rules are defense in depth, not isolation from shell execution or malicious repository changes.
- Verification output is bounded for storage, not during capture. Store no secrets; output hashes do not substitute for retained full logs.
