# Architecture v0.1

The semantic kernel separates durable meaning from intelligence and agency. The Python package contains the canonical validation, revision and graph retrieval API; the CLI is the first adapter for human and AI consumers. Git provides review, transport and audit history. JSON atom files are canonical; indexes, generated docs, vectors and other views should be rebuildable. No hosted model, external service, embedding dependency, or server is required.

## Data layout
`knowledge/atoms/<stable-id>/<8-digit-revision>.json`. Required fields: schema_version, id, revision, kind, title, body, author, recorded_at (offset-aware), status, context (object), tags, sources, links. Work atoms also have `work`. Links have type, target, optional revision. Unpinned references intentionally follow the latest version; pinned references resolve a particular version. Graph retrieval includes outgoing links and incoming links from current atoms, bounded by depth and node limit. It does not infer logical truth. Search is deterministic lexical matching and is not semantic embedding search.

Epistemic status and work lifecycle are independent. `verified` is a declaration requiring a source or derivation, not an automated proof. Evidence produced by CLI verification records argv, actual exit code, output excerpt and hash. Closure requires a pinned passing evidence atom for the immediately previous work revision, a review reference and a feedback statement. This protects the ordinary CLI workflow but does not bind evidence to a cryptographic source-tree snapshot or authenticate reviewer identity.

## Boundaries
- Single local workspace and trusted writers; hard-link publication requires a filesystem supporting hard links. Optimistic revision conflicts protect individual revisions, not multi-atom transactions. Git merges require review and validation.
- Context is extensible JSON; formal ontology, RDF/OWL export, temporal validity, access controls, truth maintenance, relationship-as-atom metadata and semantic search are future work. Do not conflate a schema-valid claim with a true claim.
- No HTTP API/UI/MCP server yet. CLI access via OpenCode shell is enough for the first iteration. Add MCP only after actual agent friction justifies it.
- No autonomous scheduler. A human invokes a bounded work cycle. Agent permission rules are defense in depth, not isolation from shell execution or malicious repository changes.
- Verification output is bounded for storage, not during capture. Store no secrets; output hashes do not substitute for retained full logs.
