import json
import os
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

from kos.store import Store, atom, canonical


class CreateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.store = Store(self.directory / 'knowledge')

    def cli(self, *args, data=None, env=None):
        return subprocess.run(
            [sys.executable, '-m', 'kos', '--root', str(self.store.root), *args],
            input=data, capture_output=True, check=False, env=env,
        )

    def create(self, *options, kind='claim', title='A title', data=None):
        return self.cli('create', kind, '--title', title, *options, data=data)

    def seed(self, id, *, kind='claim', title='Seed'):
        return self.store.put(atom(id, kind, title, 'Body', author='seed'), expected_revision=0)

    def saved(self, result, *, stderr=b''):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, stderr)
        saved = json.loads(result.stdout)
        self.assertEqual(result.stdout, canonical(saved).encode('utf-8'))
        self.assertEqual(self.store.get(saved['id']), saved)
        return saved

    def snapshot(self):
        root = self.store.root
        return (root.exists(), {
            path.relative_to(root): path.read_bytes() if path.is_file() else None
            for path in root.rglob('*')
        })

    def rejects(self, *options, kind='claim', title='A title', data=None):
        before = self.snapshot()
        result = self.create(*options, kind=kind, title=title, data=data)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, b'')
        self.assertTrue(result.stderr)
        self.assertNotIn(b'possible duplicate', result.stderr)
        self.assertEqual(self.snapshot(), before)

    def generated_id(self, saved, prefix):
        self.assertRegex(saved['id'], rf'^{prefix}[0-9a-f]{{32}}$')
        self.assertEqual(uuid.UUID(hex=saved['id'][2:]).version, 4)

    def test_defaults(self):
        saved = self.saved(self.create('--author', 'Writer', '--body', 'Hello'))
        self.generated_id(saved, 'A-')
        self.assertEqual(saved, {
            'id': saved['id'], 'recorded_at': saved['recorded_at'], 'schema_version': 1,
            'revision': 1, 'kind': 'claim', 'title': 'A title', 'body': 'Hello',
            'author': 'Writer', 'status': 'reported', 'context': {},
            'tags': [], 'sources': [], 'links': [],
        })
        evidence = self.saved(self.create('--author', 'Writer', '--body', 'Report', kind='evidence'))
        self.generated_id(evidence, 'E-')
        self.assertEqual(evidence['sources'], [])
        self.assertEqual(evidence['status'], 'reported')

    def test_add_compatibility(self):
        on_disk = atom('A-file', 'claim', 'Original title', 'Raw JSON', author='writer')
        path = self.directory / 'atom.json'
        path.write_text(canonical(on_disk), encoding='utf-8')
        self.assertEqual(self.saved(self.cli('add', str(path))), on_disk)
        via_stdin = {**on_disk, 'id': 'A-stdin'}
        self.assertEqual(self.saved(self.cli('add', '-', data=canonical(via_stdin).encode())), via_stdin)

    def test_body_file_and_stdin_preserve_utf8_and_line_endings(self):
        body = 'Línea uno\r\n第二行\n'
        path = self.directory / 'body.txt'
        path.write_bytes(body.encode('utf-8'))
        for source in (str(path), '-'):
            with self.subTest(source=source):
                result = self.cli('create', 'claim', '--title', source, '--author', 'Writer',
                                  '--body-file', source,
                                  data=body.encode('utf-8') if source == '-' else None,
                                  env={**os.environ, 'PYTHONIOENCODING': 'ascii'})
                self.assertEqual(self.saved(result)['body'], body)

    def test_invalid_body_and_missing_author(self):
        invalid_utf8 = self.directory / 'bad.txt'
        invalid_utf8.write_bytes(b'\xff')
        for options in (
            ['--body', 'Body'],
            ['--author', 'Writer'],
            ['--author', 'Writer', '--body', 'Body', '--body-file', '-'],
            ['--author', 'Writer', '--body', '  '],
            ['--author', '', '--body', 'Body'],
            ['--author', 'Writer', '--body-file', str(self.directory / 'missing')],
            ['--author', 'Writer', '--body-file', str(invalid_utf8)],
            ['--author', 'Writer', '--body-file', '-'],
        ):
            with self.subTest(options=options):
                self.rejects(*options, data=b'\xff')

    def test_explicit_provenance_roundtrip_with_pinned_and_unpinned_links(self):
        self.seed('A-target')
        self.store.revise('A-target', {'body': 'Changed'}, expected_revision=1, author='seed')
        saved = self.saved(self.create(
            '--author', 'Writer', '--body', 'Body', '--id', 'A-custom', '--status', 'verified',
            '--context', '{"study":{"n":2},"result":false}', '--tag', 'first', '--tag', 'two words',
            '--source', 'docs/architecture.md', '--source', 'https://example.test/record',
            '--link', 'derives_from:A-target@1', '--link', 'relates_to:A-target',
        ))
        self.assertEqual(saved['id'], 'A-custom')
        self.assertEqual(saved['status'], 'verified')
        self.assertEqual(saved['context'], {'study': {'n': 2}, 'result': False})
        self.assertEqual(saved['tags'], ['first', 'two words'])
        self.assertEqual(saved['sources'], ['docs/architecture.md', 'https://example.test/record'])
        self.assertEqual(saved['links'], [
            {'type': 'derives_from', 'target': 'A-target', 'revision': 1},
            {'type': 'relates_to', 'target': 'A-target'},
        ])
        self.assertEqual({(entry['atom']['id'], entry['atom']['revision'])
                          for entry in self.store.context('A-custom')['nodes']},
                         {('A-custom', 1), ('A-target', 1), ('A-target', 2)})

    def test_rejects_bad_context_even_when_falsy(self):
        options = ('--author', 'Writer', '--body', 'Body')
        for value in ('{oops}', 'null', '[]', '["x"]', '""', '0', 'false',
                      '{"verification":null}', '{"nested":[NaN]}', r'{"s":"\ud800"}'):
            with self.subTest(value=value):
                self.rejects(*options, '--context', value)

    def test_invalids_have_no_changes_or_duplicate_hint(self):
        self.seed('A-target', title='A title')
        options = ('--author', 'Writer', '--body', 'Body')
        for link in ('supports', 'supports:', ':A-target', 'invalid:A-target', 'supports:../oops',
                     'supports:A-target@', 'supports:A-target@0', 'supports:A-target@-1',
                     'supports:A-target@+1', 'supports:A-target@１', 'supports:A-target@1@1',
                     'supports:A-target@2', 'supports:A-missing'):
            with self.subTest(link=link):
                self.rejects(*options, '--link', link)
        for args in (
            ('--id', 'A-target'), ('--id', '../oops'), ('--id', ''),
            ('--id', 'A-custom', '--link', 'supports:A-custom'),
            ('--status', 'verified'), ('--status', 'invented'), ('--tag', ' '), ('--source', ''),
        ):
            with self.subTest(args=args):
                self.rejects(*options, *args)
        self.rejects(*options, kind='unknown')

    def test_work_gates(self):
        options = ('--author', 'Writer', '--body', 'Body')
        for args in (
            (), ('--priority', '2'), ('--accept', 'Check'),
            ('--priority', '0', '--accept', 'Check'), ('--priority', '6', '--accept', 'Check'),
            ('--priority', '1', '--accept', ' '),
            ('--priority', '1', '--accept', 'Check', '--state', 'active'),
            ('--priority', '1', '--accept', 'Check', '--owner', 'Writer'),
        ):
            with self.subTest(args=args):
                self.rejects(*options, *args, kind='work')
        self.rejects(*options, '--priority', '2')
        self.rejects(*options, '--accept', 'Check')
        saved = self.saved(self.create(*options, '--priority', '3', '--accept', 'First',
                                       '--accept', 'Second', kind='work'))
        self.generated_id(saved, 'W-')
        self.assertEqual(saved['work'], {'state': 'ready', 'priority': 3,
                                        'acceptance': ['First', 'Second']})

    def test_duplicate_hint_is_bounded_sorted_and_latest_only(self):
        for id in ('A-d', 'A-c', 'A-a'):
            self.seed(id, title=' \tStraße test ')
        self.seed('A-0-old', title='strasse test')
        self.store.revise('A-0-old', {'title': 'Different'}, expected_revision=1, author='seed')
        self.seed('A-1-wrong-kind', kind='observation', title='strasse test')
        self.seed('A-2-not-exact', title='strasse test!')
        self.seed('A-b', title='Different')
        self.store.revise('A-b', {'title': 'STRASSE\u00a0test'}, expected_revision=1, author='seed')

        result = self.create('--author', 'Writer', '--body', 'Body', '--id', 'A-new',
                             title='strasse \n Test')
        self.saved(result, stderr=b'kos: possible duplicate titles: A-a@1, A-b@2, A-c@1\n')
        self.assertEqual(self.store.validate(), {'atoms': 8, 'revisions': 10})
