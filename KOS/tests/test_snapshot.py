import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from kos.snapshot import SnapshotError, source_snapshot
from kos.store import Store, atom, canonical

CHECKOUT = Path(__file__).resolve().parents[1]


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.project = self.base / 'project'
        self.write('kos/__main__.py', b'# marker\r\n')
        self.write('pyproject.toml', b'[project]\nname = "fixture"\n')
        # An in-scope atom store must not perturb the source fingerprint.
        self.root = self.project / 'docs' / 'knowledge'
        self.store = Store(self.root)

    def write(self, name, data=b'fixture', *, project=None):
        path = (project or self.project) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def snapshot(self):
        return source_snapshot(self.store.atoms, project=self.project)

    def cli(self, *args, cwd=None):
        env = {**os.environ, 'PYTHONPATH': str(CHECKOUT)}
        return subprocess.run(
            [sys.executable, '-m', 'kos', '--root', str(self.root), *args],
            cwd=cwd or self.project, env=env, capture_output=True, text=True,
        )

    def active_work(self):
        ready = atom('W', 'work', 'Work', 'Test body', author='test',
                     work={'state': 'ready', 'priority': 1, 'acceptance': ['Checks pass']})
        self.store.put(ready, expected_revision=0)
        return self.store.revise(
            'W', {'work': {**ready['work'], 'state': 'active', 'owner': 'test'}},
            expected_revision=1, author='test',
        )

    def verify(self, code='pass', **kwargs):
        return self.cli('verify', '--author', 'test', 'W', '--', sys.executable, '-c', code, **kwargs)

    def finish(self, evidence):
        return self.cli('finish', 'W', '--expect', '2', '--author', 'test',
                        '--evidence', evidence, '--review', 'r', '--feedback', 'f')

    def done_patch(self, evidence):
        return {
            'work': {**self.store.get('W')['work'], 'state': 'done', 'review': 'r', 'feedback': 'f'},
            'links': [{'type': 'evaluates', 'target': evidence, 'revision': 1}],
        }

    def test_digest_reproducibility_and_exact_manifest(self):
        self.write('tests/z.txt', b'raw\x00\xff')
        self.write('docs/é.md', b'doc')
        paths = ('docs/é.md', 'kos/__main__.py', 'pyproject.toml', 'tests/z.txt')
        pairs = [(p, hashlib.sha256((self.project / p).read_bytes()).hexdigest()) for p in paths]
        manifest = json.dumps(pairs, ensure_ascii=True, separators=(',', ':')).encode('ascii')
        digest = hashlib.sha256(manifest).hexdigest()
        self.assertEqual(self.snapshot(), digest)
        other = self.base / 'other'
        for path in reversed(paths):
            self.write(path, (self.project / path).read_bytes(), project=other)
        self.assertEqual(source_snapshot(self.base / 'external' / 'atoms', project=other), digest)
        (self.project / 'tests/z.txt').touch()
        self.assertEqual(self.snapshot(), digest)

    def test_inclusions_and_exclusions(self):
        baseline = self.snapshot()
        for path in ('kos/__pycache__/x.pyc', 'tests/build/result', 'benchmarks/dist/result',
                     'docs/.env.local', '.opencode/private.PEM', '.github/workflow.pyc',
                     'docs/knowledge/atoms/E/00000001.json', 'outside.txt'):
            self.write(path)
        self.assertEqual(self.snapshot(), baseline)
        for path in ('kos/new.py', 'tests/new.py', 'benchmarks/scenario.json',
                     'docs/new.md', '.github/workflows/test.yml', '.opencode/commands/new.md',
                     'Makefile', 'uv.lock', 'README.md', 'AGENTS.md', 'opencode.json', '.gitignore',
                     'docs/knowledge/adjacent.md'):
            with self.subTest(path=path):
                added = self.write(path)
                self.assertNotEqual(self.snapshot(), baseline)
                added.unlink()
                self.assertEqual(self.snapshot(), baseline)

    def test_lockfile_changes_and_removal_invalidate_verification(self):
        lock = self.write('uv.lock', b'version = 1\n')
        self.active_work()
        first = self.verify()
        self.assertEqual(first.returncode, 0, first.stderr)
        first_id = json.loads(first.stdout)['id']
        lock.write_bytes(b'version = 2\n')
        rejected = self.finish(first_id)
        self.assertEqual(rejected.returncode, 2)
        self.assertIn('source snapshot changed', rejected.stderr)
        second = self.verify()
        self.assertEqual(second.returncode, 0, second.stderr)
        lock.unlink()
        rejected = self.finish(json.loads(second.stdout)['id'])
        self.assertEqual(rejected.returncode, 2)
        self.assertIn('source snapshot changed', rejected.stderr)
        third = self.verify()
        self.assertEqual(third.returncode, 0, third.stderr)
        finished = self.finish(json.loads(third.stdout)['id'])
        self.assertEqual(finished.returncode, 0, finished.stderr)

    def test_atom_store_reached_through_external_alias_is_still_excluded(self):
        baseline = self.snapshot()
        self.write('docs/knowledge/atoms/E/00000001.json')
        alias = self.base / 'alias'
        alias.symlink_to(self.root, target_is_directory=True)
        self.assertEqual(source_snapshot(alias / 'atoms', project=self.project), baseline)

    def test_stale_finish_and_revise_then_reverify(self):
        self.active_work()
        first = self.verify()
        self.assertEqual(first.returncode, 0, first.stderr)
        evidence = json.loads(first.stdout)
        checked = evidence['context']['verification']['source_snapshot']
        self.assertEqual(checked, {'version': 2, 'before': self.snapshot(), 'after': self.snapshot()})
        changed = self.write('tests/untracked.py')
        for rejected in (self.finish(evidence['id']),
                         self.cli('revise', 'W', str(self.write('patch.json', canonical(
                             self.done_patch(evidence['id'])).encode())), '--expect', '2', '--author', 'test')):
            self.assertEqual(rejected.returncode, 2)
            self.assertIn('source snapshot changed', rejected.stderr)
        self.assertEqual(self.store.get('W')['revision'], 2)
        second = self.verify()
        self.assertEqual(second.returncode, 0, second.stderr)
        latest = json.loads(second.stdout)
        finished = self.finish(latest['id'])
        self.assertEqual(finished.returncode, 0, finished.stderr)
        changed.unlink()
        self.assertEqual(self.store.validate(), {'atoms': 3, 'revisions': 5})

    def test_drift_keeps_actual_exit_and_cannot_close_even_after_restore(self):
        self.active_work()
        result = self.verify("from pathlib import Path; Path('tests').mkdir(); Path('tests/drift').touch()")
        self.assertEqual(result.returncode, 1, result.stderr)
        evidence = json.loads(result.stdout)
        verification = evidence['context']['verification']
        samples = verification['source_snapshot']
        self.assertEqual(verification['exit_code'], 0)
        self.assertNotEqual(samples['before'], samples['after'])
        self.assertEqual(samples['after'], self.snapshot())
        (self.project / 'tests/drift').unlink()
        self.assertEqual(samples['before'], self.snapshot())
        rejected = self.finish(evidence['id'])
        self.assertEqual(rejected.returncode, 2)
        self.assertIn('matching source snapshots', rejected.stderr)

    def test_pre_scan_failure_does_not_run_command_or_write_evidence(self):
        self.active_work()
        other = self.base / 'not-project'
        other.mkdir()
        result = self.verify("from pathlib import Path; Path('ran').touch()", cwd=other)
        self.assertEqual(result.returncode, 2)
        self.assertIn('requires the KOS project cwd', result.stderr)
        self.assertFalse((other / 'ran').exists())
        self.assertEqual(self.store.validate(), {'atoms': 1, 'revisions': 2})

    def test_post_scan_failure_records_nonclosing_evidence(self):
        self.active_work()
        result = self.verify("from pathlib import Path; Path('pyproject.toml').unlink()")
        self.assertEqual(result.returncode, 1, result.stderr)
        evidence = json.loads(result.stdout)
        verification = evidence['context']['verification']
        self.assertEqual(verification['exit_code'], 0)
        self.assertIsNone(verification['source_snapshot']['after'])
        self.assertIn('requires the KOS project cwd', verification['source_snapshot']['error'])
        self.assertEqual(self.finish(evidence['id']).returncode, 2)
        self.assertEqual(self.store.validate(), {'atoms': 2, 'revisions': 3})

    def test_legacy_evidence_cannot_close_but_history_still_validates(self):
        active = self.active_work()
        self.store.put(atom(
            'E-legacy', 'evidence', 'Verification', 'old output', author='test', status='observed',
            context={'verification': {'work_id': 'W', 'exit_code': 0}},
            links=[{'type': 'evaluates', 'target': 'W', 'revision': 2}],
        ), expected_revision=0)
        refused = self.finish('E-legacy')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('matching source snapshots', refused.stderr)
        # Simulate the historic revision written by an older KOS.
        historical = {**active, **self.done_patch('E-legacy'), 'revision': 3}
        (self.store.atoms / 'W/00000003.json').write_text(canonical(historical), encoding='utf-8')
        (self.project / 'pyproject.toml').unlink()
        self.assertEqual(self.store.validate(), {'atoms': 2, 'revisions': 4})

    def test_version_one_evidence_cannot_close_but_history_still_validates(self):
        active = self.active_work()
        digest = self.snapshot()
        self.store.put(atom(
            'E-v1', 'evidence', 'Verification', 'old output', author='test', status='observed',
            context={'verification': {'work_id': 'W', 'exit_code': 0,
                                      'source_snapshot': {'version': 1, 'before': digest, 'after': digest}}},
            links=[{'type': 'evaluates', 'target': 'W', 'revision': 2}],
        ), expected_revision=0)
        refused = self.finish('E-v1')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('matching source snapshots', refused.stderr)
        historical = {**active, **self.done_patch('E-v1'), 'revision': 3}
        (self.store.atoms / 'W/00000003.json').write_text(canonical(historical), encoding='utf-8')
        self.assertEqual(self.store.validate(), {'atoms': 2, 'revisions': 4})

    def test_rejects_in_scope_symlink_special_file_and_scan_error(self):
        link = self.project / 'kos/link'
        link.symlink_to(self.base / 'missing')
        with self.assertRaisesRegex(SnapshotError, 'unexpected .* entry type'):
            self.snapshot()
        link.unlink()
        if hasattr(os, 'mkfifo'):
            os.mkfifo(link)
            with self.assertRaisesRegex(SnapshotError, 'unexpected .* entry type'):
                self.snapshot()
            link.unlink()
        with patch.object(Path, 'iterdir', side_effect=PermissionError()):
            with self.assertRaisesRegex(SnapshotError, 'cannot read .* entry'):
                self.snapshot()


if __name__ == '__main__':
    unittest.main()
