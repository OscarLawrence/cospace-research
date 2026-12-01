import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import unittest

from benchmarks import w002
from kos.store import atom


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.snapshot = Path(scratch.name) / "snapshot with spaces"
        shutil.copytree(ROOT / "kos", self.snapshot / "kos", ignore=shutil.ignore_patterns("__pycache__"))
        (self.snapshot / "docs").mkdir()
        (self.snapshot / "README.md").write_text("# JSON Git storage constraints\nSee D-001@1.\n")
        (self.snapshot / "AGENTS.md").write_text("Workflow overview.\n")
        (self.snapshot / "docs/workflow.md").write_text("Unrelated overview.\n")
        self.write_atom("D-001", "decision", 1, "JSON Git storage constraints")
        self.write_atom("D-001", "decision", 2, "JSON Git")
        self.write_atom("R-001", "requirement", 1, "Resume chat history acceptance criteria")
        self.write_atom("R-002", "requirement", 1, "Scope change passing evidence review feedback")

    def write_atom(self, id_, kind, revision, title):
        record = atom(id_, kind, title, "Fixture body.", author="test")
        record["revision"] = revision
        path = self.snapshot / "knowledge/atoms" / id_ / f"{revision:08d}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record), encoding="utf-8")
        return path

    def run_benchmark(self, snapshot, runs=2):
        return subprocess.run(
            [sys.executable, "-B", str(w002.SCRIPT), "--snapshot", str(snapshot), "--runs", str(runs)],
            cwd=snapshot.parent,
            env={**os.environ, "KOS_ROOT": str(snapshot.parent / "wrong-knowledge")},
            capture_output=True, text=True, timeout=30,
        )

    def test_replay_preserves_rankings_identity_and_snapshot(self):
        paths_before = {path: path.read_bytes() for path in self.snapshot.rglob("*") if path.is_file()}
        other = self.snapshot.parent / "relocated"
        shutil.copytree(self.snapshot, other)
        outputs = [self.run_benchmark(snapshot) for snapshot in (self.snapshot, other)]
        for output in outputs:
            self.assertEqual(output.returncode, 0, output.stderr)
        left, right = [json.loads(output.stdout) for output in outputs]
        self.assertEqual(left["provenance"]["snapshot_content"], right["provenance"]["snapshot_content"])
        self.assertNotEqual(left["provenance"]["snapshot_path"], right["provenance"]["snapshot_path"])
        self.assertEqual(left["summary"], right["summary"])
        self.assertEqual(left["limit"], 5)
        for index, (case, repeat) in enumerate(zip(left["cases"], right["cases"])):
            self.assertEqual(case["query_terms"], w002.terms(case["query"]))
            first = list(w002.ARMS[::1 if index % 2 == 0 else -1])
            self.assertEqual(case["arm_order_by_repetition"], [first, first[::-1]])
            for arm in w002.ARMS:
                result = case["arms"][arm]
                self.assertEqual(result["ranking"], repeat["arms"][arm]["ranking"])
                self.assertLessEqual(len(result["ranking"]), 5)
                self.assertEqual(len(result["samples_ns"]), 2)
                self.assertEqual(result["median_ns"], statistics.median(result["samples_ns"]))
        storage = left["cases"][0]["arms"]
        self.assertEqual(storage["baseline"]["ranking"], [
            {"path": "README.md"},
            {"path": "knowledge/atoms/D-001/00000002.json", "id": "D-001", "revision": 2},
        ])
        self.assertEqual(storage["kos"]["ranking"], [{"id": "D-001", "revision": 2}])
        for arm in w002.ARMS:
            self.assertEqual(storage[arm]["gold"], [{"id": "D-001", "revision": 1, "rank": None}])
            self.assertEqual(left["summary"][arm]["hits"], 2)
            self.assertEqual(left["summary"][arm]["denominator"], 3)
        self.assertEqual(
            paths_before, {path: path.read_bytes() for path in self.snapshot.rglob("*") if path.is_file()},
        )
        (other / "README.md").write_text("Changed corpus.\n", encoding="utf-8")
        self.assertNotEqual(left["provenance"]["snapshot_content"], w002.snapshot_identity(other))

    def test_coverage_counts_only_the_exact_revision_inside_budget(self):
        gold = [{"id": "D-001", "revision": 1}]
        ranking = [{"path": "README.md"}, {"id": "D-001", "revision": 2}]
        result = w002.coverage(ranking + gold, gold)
        self.assertEqual((result["hits"], result["denominator"], result["gold"][0]["rank"]), (1, 1, 3))
        self.assertEqual(w002.coverage(ranking + [{}] * 3 + gold, gold)["hits"], 0)

    def test_incomplete_corpus_and_subprocess_failures_are_clear(self):
        original_readme = (self.snapshot / "README.md").read_bytes()
        (self.snapshot / "README.md").unlink()
        output = self.run_benchmark(self.snapshot, runs=1)
        self.assertEqual(output.returncode, 2)
        self.assertIn("incomplete", output.stderr)
        self.assertEqual(output.stdout, "")
        (self.snapshot / "README.md").write_bytes(original_readme)
        (self.snapshot / "kos/__main__.py").write_text("raise SystemExit('fixture failure')\n")
        output = self.run_benchmark(self.snapshot, runs=1)
        self.assertEqual(output.returncode, 2)
        self.assertIn("kos subprocess failed", output.stderr)
        self.assertIn("fixture failure", output.stderr)
        self.assertEqual(output.stdout, "")


if __name__ == "__main__":
    unittest.main()
