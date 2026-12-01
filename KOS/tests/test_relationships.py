import json
import subprocess
import sys
import tempfile
import unittest

from kos.store import KosError, Store, atom


START = '2024-02-29T12:00:00Z'
END = '2024-02-29T13:00:00Z'


def link(target, *, validity=None, **fields):
    edge = {'type': 'supports', 'target': target, **fields}
    if validity is not None:
        edge['qualifiers'] = {'validity': validity}
    return edge


def nodes(result):
    return [(n['atom']['id'], n['atom']['revision'], n['distance']) for n in result['nodes']]


class RelationshipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.st = Store(tmp.name)
        self.add('A')

    def add(self, id, *links):
        return self.st.put(atom(id, 'claim', id, 'a claim', author='test', links=links), expected_revision=0)

    def revise(self, id, **patch):
        return self.st.revise(id, patch, expected_revision=1, author='test')

    def cli(self, *args, data=None):
        return subprocess.run(
            [sys.executable, '-m', 'kos', '--root', str(self.st.root), *args],
            input=json.dumps(data) if data is not None else None, capture_output=True, text=True,
        )

    def test_bad_qualifiers_are_not_published(self):
        invalid = [
            None, [], {}, {'typo': {}}, {'context': []}, {'sources': 'citation'},
            {'sources': [' \t']}, {'sources': [42]}, {'validity': {}}, {'validity': None},
            {'validity': {'start': START}}, {'validity': {'from': None}},
            {'validity': {'from': END, 'until': START}},
            {'validity': {'from': START, 'until': '2024-02-29T13:00:00+01:00'}},
        ]
        bad_stamps = (
            '2024-02-29T12:00Z', '2024-02-29T12:00:00', '2024-02-29 12:00:00Z',
            '2024-02-29T12:00:00+0100', '2024-02-29T12:00:00+00:60', '2024-02-29T12:00:00-24:00',
            '2024-02-29T12:00:00.1234567Z', '2024-02-29T12:00:00,1Z',
            '2024-02-29T12:00:00Z\n', '2024-02-29t12:00:00z', '2023-02-29T12:00:00Z',
            '0000-01-01T12:00:00Z', '2024-02-29T24:00:00Z', '2024-02-29T12:60:00Z', '2024-02-29T12:00:60Z',
        )
        invalid.extend({'validity': {'from': s}} for s in bad_stamps)
        for qualifiers in invalid:
            with self.subTest(qualifiers=qualifiers):
                draft = atom('B', 'claim', 'B', 'body', author='test')
                draft['links'] = [link('A', qualifiers=qualifiers)]
                with self.assertRaises(KosError):
                    self.st.put(draft, expected_revision=0)
                self.assertEqual(self.st.history('B'), [])
        for stamp in bad_stamps:
            with self.subTest(at=stamp), self.assertRaises(KosError):
                self.st.context('A', depth=0, at=stamp)

    def test_control_links_and_reference_checks_are_time_independent(self):
        for relation in ('depends_on', 'evaluates', 'derives_from'):
            with self.subTest(relation=relation):
                with self.assertRaisesRegex(KosError, 'cannot have validity'):
                    self.add('B', link('A', type=relation, validity={'from': START}))
                self.assertEqual(self.st.history('B'), [])
        control = link('A', type='depends_on', qualifiers={'context': {}, 'sources': ['origin']})
        self.add('B', control)
        self.assertEqual(nodes(self.st.context('B', at=END)), [('B', 1, 0), ('A', 1, 1)])
        with self.assertRaisesRegex(KosError, 'unknown atom/revision'):
            self.revise('B', links=[link('A', revision=2, validity={'until': START})])
        self.assertEqual(self.st.get('B')['links'], [control])

    def test_json_round_trip_and_revise_preserve_historical_bytes(self):
        first = link('A', qualifiers={
            'validity': {'from': START}, 'sources': ['kept verbatim  '],
            'context': {'scope': ['field', {'confirmed': False}]},
        })
        draft = atom('B', 'claim', 'B', 'body', author='test', links=[first])
        published = self.cli('add', '-', data=draft)
        self.assertEqual(published.returncode, 0, published.stderr)
        self.assertEqual(json.loads(published.stdout), draft)
        path = self.st.atoms / 'B' / '00000001.json'
        original = path.read_bytes()
        second = link('A', validity={'until': START})
        revised = self.cli('revise', 'B', '-', '--expect', '1', '--author', 'test', data={'links': [second]})
        self.assertEqual(revised.returncode, 0, revised.stderr)
        self.assertEqual(json.loads(revised.stdout)['links'], [second])
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.st.history('B')[0], draft)
        self.assertEqual(self.st.validate(), {'atoms': 2, 'revisions': 3})

    def test_filters_in_both_directions_without_merging_claims(self):
        # Two claims between A and B have disjoint windows; neither replaces the other.
        claims = [
            link('A', validity={'from': '2024-02-29T13:00:00+01:00', 'until': END}),
            link('A', validity={'from': '2024-02-29T13:00:00.000001Z'}),
        ]
        b = self.add('B', *claims)
        self.add('C', link('A', validity={'until': START}))
        self.add('D', link('A', qualifiers={'context': {'site': 'unknown'}}))
        cases = (
            (None, ['B', 'C', 'D']),
            ('2024-02-29T12:59:59.999999+01:00', ['C', 'D']),
            (START, ['B', 'D']),
            (END, ['D']),
            ('2024-02-29T08:00:00.000001-05:00', ['B', 'D']),
        )
        for stamp, matching in cases:
            with self.subTest(at=stamp):
                self.assertEqual(nodes(self.st.context('A', at=stamp)),
                                 [('A', 1, 0)] + [(id, 1, 1) for id in matching])
                for id in ('B', 'C', 'D'):
                    result = self.st.context(id, at=stamp)
                    self.assertEqual(nodes(result), [(id, 1, 0)] + ([('A', 1, 1)] if id in matching else []))
                    if id == 'B':
                        self.assertEqual(result['nodes'][0]['atom'], b)
        result = self.st.context('A', depth=4, limit=2, at=START)
        self.assertEqual(nodes(result), [('A', 1, 0), ('B', 1, 1)])
        self.assertTrue(result['truncated'])
        self.assertFalse(self.st.context('A', depth=4, limit=3, at=START)['truncated'])

    def test_compare_boundary_instants_without_utc_overflow(self):
        start = '0001-01-01T00:00:00+23:59'
        end = '9999-12-31T23:59:59-23:59'
        self.add('B', link('A', validity={'from': start, 'until': end}))
        for stamp in (start, '0001-01-01T00:00:00Z', '9999-12-31T23:59:59Z'):
            self.assertEqual(len(nodes(self.st.context('A', at=stamp))), 2)
        self.assertEqual(nodes(self.st.context('B', at=end)), [('B', 1, 0)])

    def test_historical_root_uses_exact_pins_and_only_latest_sources(self):
        self.add('Pinned', link('A', revision=1, validity={'from': START}))
        self.add('Floating', link('A'))
        self.add('Moved', link('A', revision=1))
        self.revise('A', body='new target revision')
        self.revise('Moved', links=[link('A', revision=2)])
        targets = {('Pinned', None): 1, ('Floating', None): 2, ('Moved', 1): 1, ('Moved', 2): 2}
        for (id, revision), target_revision in targets.items():
            with self.subTest(root=id, revision=revision):
                self.assertEqual(nodes(self.st.context(id, revision=revision, at=START)),
                                 [(id, revision or 1, 0), ('A', target_revision, 1)])
        self.assertEqual(nodes(self.st.context('A', revision=1, at=START)), [('A', 1, 0), ('Pinned', 1, 1)])
        self.assertEqual(nodes(self.st.context('A', revision=1, at='2000-01-01T00:00:00Z')), [('A', 1, 0)])
        self.assertEqual(nodes(self.st.context('A')), [('A', 2, 0), ('Floating', 1, 1), ('Moved', 2, 1)])
        # Following the historical pin must not pull the floating/moved backlinks into A@1.
        self.assertEqual(nodes(self.st.context('Pinned', depth=2)), [('Pinned', 1, 0), ('A', 1, 1)])

    def test_context_cli_accepts_revision_and_at(self):
        self.add('B', link('A', revision=1, validity={'from': START, 'until': END}))
        self.revise('A', body='current')
        for stamp, expected in ((START, [('A', 1, 0), ('B', 1, 1)]), (END, [('A', 1, 0)])):
            result = self.cli('context', 'A', '--revision', '1', '--at', stamp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(nodes(json.loads(result.stdout)), expected)
        for flag, value in (('--revision', '3'), ('--at', '2024-02-29T12:00Z')):
            result = self.cli('context', 'A', flag, value)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(result.stdout, '')
            self.assertTrue(result.stderr.startswith('kos: '))
