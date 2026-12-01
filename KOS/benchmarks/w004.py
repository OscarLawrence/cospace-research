"""Replay a synthetic authoring task: python3 benchmarks/w004.py from the KOS root.

Counts fields and CLI calls for scripted paths, not time or operator effort.
All writes go to disposable stores; no real source document is represented.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path


TITLE = "Glossary heading uses sentence case"
COMMON = {
    "kind": "observation",
    "title": TITLE,
    "body": "The fixture glossary uses sentence case for section headings.",
    "author": "dogfood-fixture",
    "status": "observed",
    "context": {"fixture": "glossary"},
    "tags": ["docs"],
    "sources": ["fixture/glossary.md#headings"],
}
SEED = {
    **COMMON, "id": "A-seed", "schema_version": 1, "revision": 1,
    "recorded_at": "2026-01-01T00:00:00+00:00", "links": [],
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def cli(root, *args, data=None, code=0):
    result = subprocess.run(
        [sys.executable, "-B", "-m", "kos", "--root", str(root), *args],
        input=None if data is None else json.dumps(data),
        capture_output=True, text=True, check=False,
    )
    require(result.returncode == code, f"{args}: {result.returncode}: {result.stderr}")
    return result


def manifest(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*.json"))}


def run_arm(root, arm, case):
    cli(root, "add", "-", data={**SEED, "title": TITLE if case == "duplicate" else "Fixture"})
    seed = manifest(root)
    calls = []

    def submit(revision, code=0):
        atom_content = {**COMMON, "links": [
            {"type": "relates_to", "target": "A-seed", "revision": revision},
        ]}
        calls.append("submit")
        if arm == "add":
            result = cli(root, "add", "-", code=code, data={
                **atom_content, "id": "A-new", "schema_version": 1, "revision": 1,
                "recorded_at": "2026-01-01T00:00:00+00:00",
            })
        else:
            result = cli(
                root, "create", COMMON["kind"], "--title", TITLE, "--body", COMMON["body"],
                "--author", COMMON["author"], "--status", COMMON["status"],
                "--context", json.dumps(COMMON["context"]), "--tag", COMMON["tags"][0],
                "--source", COMMON["sources"][0], "--link", f"relates_to:A-seed@{revision}",
                code=code,
            )
        return result, atom_content

    diagnostic = None
    duplicate = None
    if case == "repair":
        refused, _ = submit(999999, code=2)
        diagnostic = refused.stderr.strip()
        require(not refused.stdout and "A-seed@999999" in diagnostic and manifest(root) == seed,
                f"{arm} did not reject the bad pin cleanly")
    if case == "duplicate" and arm == "add":
        calls.append("lookup")
        hits = json.loads(cli(root, "search", TITLE, "--kind", COMMON["kind"]).stdout)
        require([hit["id"] for hit in hits] == ["A-seed"], "baseline lookup missed seeded duplicate")
        require(manifest(root) == seed, "baseline lookup changed the store")
        duplicate = {"match": "A-seed@1", "when": "before publication (separate search)"}
    result, expected = submit(1)
    created = json.loads(result.stdout)
    require(json.loads(cli(root, "show", created["id"]).stdout) == created, "readback differed")
    content = {key: value for key, value in created.items() if key not in
               {"id", "schema_version", "revision", "recorded_at"}}
    require(content == expected, "content or provenance differed")
    require(created["schema_version"] == created["revision"] == 1, "unexpected version")
    after = manifest(root)
    require(len(after) == len(seed) + 1 and all(after[p] == seed[p] for p in seed),
            "expected one new atom and no seed changes")
    require(json.loads(cli(root, "validate").stdout) == {"atoms": 2, "revisions": 2},
            "unexpected validation counts")
    if case == "duplicate" and arm == "create":
        require("A-seed@1" in result.stderr, "guided path did not hint about seeded duplicate")
        duplicate = {"match": "A-seed@1", "when": "after publication (stderr hint)"}
    else:
        require(not result.stderr, "unexpected publication diagnostic")
    managed = ["schema_version", "revision", "recorded_at", "id"] if arm == "add" else []
    return {
        "case": case, "arm": arm, "seed_manifest": seed, "actions": calls,
        "explicit_fields_per_submission": len(expected) + len(managed),
        "managed_fields_entered": managed,
        "pin_corrections": int(case == "repair"), "rejection": diagnostic,
        "duplicate": duplicate,
    }


def main():
    rows = []
    with tempfile.TemporaryDirectory(prefix="kos-w004-") as directory:
        for case in ("clean", "repair", "duplicate"):
            for order, arms in enumerate((("add", "create"), ("create", "add")), 1):
                for arm in arms:
                    row = run_arm(Path(directory) / f"{case}-{order}-{arm}", arm, case)
                    rows.append({"order": order, **row})
                require(rows[-2]["seed_manifest"] == rows[-1]["seed_manifest"],
                        "paired stores did not start with the same seed")
    print(json.dumps({"python": sys.version.split()[0], "trials": rows}, sort_keys=True))


if __name__ == "__main__":
    main()
