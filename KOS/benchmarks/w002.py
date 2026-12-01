"""Replay the W-002 retrieval comparison against an immutable KOS seed snapshot."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time


SCRIPT = Path(__file__).resolve()
CASES = SCRIPT.with_name("w002_cases.json")
LIMIT = 5
ARMS = ("baseline", "kos")
BASELINE_RULE = (
    "README.md, AGENTS.md, docs/*.md, and latest knowledge/atoms/*/*.json per atom. "
    "Distinct casefolded word tokens; one point per query term in document text and "
    "three additional points per term in Markdown ATX headings or atom title. "
    "Atom text is title, body, tags, context and work. Exclude zero scores; "
    "sort by descending score, then ascending snapshot-relative POSIX path."
)
TIMING_RULE = (
    "Wall-clock nanoseconds from immediately before subprocess.run to after it "
    "returns, including process startup, retrieval and stdout capture; excludes "
    "parent-side JSON decoding, scoring, snapshot hashing and report generation. "
    "Fresh process for both arms; filesystem caches are not cleared and fingerprinting "
    "reads the corpus before timing. No timing threshold."
)


def terms(text):
    return sorted(set(re.findall(r"\w+", text.casefold())))


def corpus_paths(snapshot):
    docs = [snapshot / name for name in ("README.md", "AGENTS.md")]
    markdown = sorted((snapshot / "docs").glob("*.md"))
    groups = [
        sorted(directory.glob("*.json"))
        for directory in sorted((snapshot / "knowledge/atoms").iterdir())
        if directory.is_dir()
    ]
    if not all(path.is_file() for path in docs) or not markdown or not groups or not all(groups):
        raise ValueError(f"incomplete README/docs/atom corpus in {snapshot}")
    return docs + markdown, groups


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot_identity(snapshot):
    docs, groups = corpus_paths(snapshot)
    if not (snapshot / "kos/__main__.py").is_file():
        raise ValueError(f"missing snapshot KOS CLI in {snapshot}")
    paths = docs + [path for group in groups for path in group]
    paths += list((snapshot / "kos").rglob("*.py"))
    manifest = [
        (path.relative_to(snapshot).as_posix(), digest(path.read_bytes()))
        for path in sorted(paths)
    ]
    return {
        "sha256": digest(json.dumps(manifest, separators=(",", ":")).encode("utf-8")),
        "file_count": len(manifest),
        "scope": "SHA-256 of compact JSON (relative path, SHA-256 of raw bytes) pairs "
                 "in path order: baseline docs, all atom JSON revisions and kos/**/*.py.",
    }


def baseline_search(snapshot, query):
    docs, groups = corpus_paths(snapshot)
    query_terms = set(terms(query))
    ranked = []
    for path in docs + [group[-1] for group in groups]:
        result = {"path": path.relative_to(snapshot).as_posix()}
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            atom = json.loads(text)
            title = atom["title"]
            text = " ".join((title, atom["body"], " ".join(atom["tags"]),
                             json.dumps(atom["context"], ensure_ascii=False),
                             json.dumps(atom.get("work", {}), ensure_ascii=False)))
            result.update(id=atom["id"], revision=atom["revision"])
        else:
            title = "\n".join(re.findall(r"^ {0,3}#{1,6}[ \t]+(.+)$", text, re.MULTILINE))
        score = len(query_terms.intersection(terms(text)))
        score += 3 * len(query_terms.intersection(terms(title)))
        if score:
            ranked.append((score, result))
    return [result for _, result in sorted(ranked, key=lambda row: (-row[0], row[1]["path"]))[:LIMIT]]


def revision_key(atom):
    return atom.get("id"), atom.get("revision")


def coverage(ranking, gold):
    ranks = {}
    for rank, atom in enumerate(ranking[:LIMIT], 1):
        ranks.setdefault(revision_key(atom), rank)
    targets = [{**atom, "rank": ranks.get(revision_key(atom))} for atom in gold]
    hits = sum(target["rank"] is not None for target in targets)
    return {"hits": hits, "denominator": len(gold), "coverage": hits / len(gold), "gold": targets}


def retrieve(snapshot, query, arm):
    if arm == "kos":
        argv = [sys.executable, "-B", "-m", "kos", "--root", str(snapshot / "knowledge"),
                "search", query, "--limit", str(LIMIT)]
    else:
        argv = [sys.executable, "-B", str(SCRIPT), "--snapshot", str(snapshot),
                "--baseline-worker", query]
    # Ensure cwd, not inherited Python import overrides, selects the snapshot module.
    env = {name: value for name, value in os.environ.items()
           if name not in ("PYTHONPATH", "PYTHONSAFEPATH", "PYTHONPYCACHEPREFIX")}
    start = time.perf_counter_ns()
    try:
        child = subprocess.run(argv, cwd=snapshot, env=env, capture_output=True, timeout=30)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{arm} subprocess timed out for {query!r}") from exc
    elapsed = time.perf_counter_ns() - start
    if child.returncode:
        diagnostic = child.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"{arm} subprocess failed ({child.returncode}) for {query!r}: {diagnostic}")
    try:
        rows = json.loads(child.stdout)
        if not isinstance(rows, list) or len(rows) > LIMIT:
            raise ValueError("expected a list within the result budget")
        if arm == "kos":
            rows = [{"id": row["id"], "revision": row["revision"]} for row in rows]
        if any(not isinstance(row, dict) for row in rows):
            raise ValueError("expected ranked result objects")
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"invalid {arm} output for {query!r}: {exc}") from exc
    return rows, elapsed


def load_cases(fixture):
    data = json.loads(fixture)
    if data["version"] != 1 or len(data["cases"]) < 3:
        raise ValueError("expected W-002 cases version 1 with at least three cases")
    seen = set()
    for case in data["cases"]:
        case_id, query, gold = case["id"], case["query"], case["gold"]
        keys = [revision_key(atom) for atom in gold]
        if (case_id in seen or not terms(query) or not case["question"].strip() or not keys
                or any(not isinstance(id_, str) or type(rev) is not int or rev < 1 for id_, rev in keys)
                or len(set(keys)) != len(keys)):
            raise ValueError(f"invalid or duplicate case: {case_id!r}")
        seen.add(case_id)
    return data


def benchmark(snapshot, runs):
    identity = snapshot_identity(snapshot)
    fixture = CASES.read_bytes()
    case_data = load_cases(fixture)
    results = []
    for index, case in enumerate(case_data["cases"]):
        query = case["query"]
        samples = {arm: [] for arm in ARMS}
        rankings = {}
        orders = []
        for repetition in range(runs):
            order = ARMS if (index + repetition) % 2 == 0 else ARMS[::-1]
            orders.append(order)
            for arm in order:
                ranking, duration = retrieve(snapshot, query, arm)
                if rankings.setdefault(arm, ranking) != ranking:
                    raise ValueError(f"{arm} ranking changed between repetitions for {case['id']}")
                samples[arm].append(duration)
        results.append({
            "id": case["id"], "question": case["question"], "query": query,
            "query_terms": terms(query), "arm_order_by_repetition": orders,
            "arms": {
                arm: {"ranking": rankings[arm], **coverage(rankings[arm], case["gold"]),
                      "samples_ns": samples[arm], "median_ns": statistics.median(samples[arm])}
                for arm in ARMS
            },
        })
    summary = {}
    for arm in ARMS:
        hits = sum(case["arms"][arm]["hits"] for case in results)
        denominator = sum(case["arms"][arm]["denominator"] for case in results)
        summary[arm] = {"hits": hits, "denominator": denominator, "coverage": hits / denominator}
    return {
        "metric": "exact gold atom ID and revision coverage@5 (not factual-answer coverage)",
        "limit": LIMIT, "runs_per_case": runs, "summary": summary, "cases": results,
        "provenance": {
            "snapshot_path": str(snapshot), "snapshot_content": identity,
            "runner_sha256": digest(SCRIPT.read_bytes()),
            "case_version": case_data["version"], "case_sha256": digest(fixture),
            "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
        },
        "protocol": {
            "baseline": BASELINE_RULE,
            "kos": "Snapshot cwd: sys.executable -B -m kos --root <snapshot>/knowledge "
                   "search <query> --limit 5; rankings as returned by the snapshot CLI.",
            "scoring": "Only returned atoms map to their own ID and revision. "
                       "Markdown paths and ID mentions do not count as gold hits. Ranks are 1-based.",
            "timing": TIMING_RULE,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=8, help="repetitions per case (default: 8)")
    parser.add_argument("--baseline-worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    snapshot = args.snapshot.resolve()
    try:
        report = (baseline_search(snapshot, args.baseline_worker) if args.baseline_worker is not None
                  else benchmark(snapshot, args.runs))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"w002: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
