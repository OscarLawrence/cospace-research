"""Canonical JSON revisions; all indexes and views are disposable."""
from __future__ import annotations
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from .snapshot import VERSION as SNAPSHOT_VERSION, SnapshotError, source_snapshot

KINDS = frozenset('entity concept claim observation relationship principle procedure hypothesis objective decision question experience requirement work evidence'.split())
STATUSES = frozenset('reported observed verified inferred hypothesized disputed refuted superseded unknown'.split())
RELATIONS = frozenset('supports contradicts depends_on relates_to derives_from implements informs addresses evaluates supersedes'.split())
WORK_STATES = frozenset('ready active blocked done'.split())
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,95}\Z')
SHA256 = re.compile(r'[0-9a-f]{64}\Z')
RELATION_TIMESTAMP = re.compile(
    r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
    r'(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])'
)
CONTROL_RELATIONS = frozenset({'depends_on', 'evaluates', 'derives_from'})

class KosError(ValueError):
    pass

def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'

def check_id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise KosError(f'invalid ID: {value!r}')
    return value

def nonempty(x):
    return isinstance(x, str) and bool(x.strip())

def _relation_timestamp(value, field):
    if isinstance(value, str) and RELATION_TIMESTAMP.fullmatch(value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise KosError(f'{field} requires an offset-aware timestamp (YYYY-MM-DDTHH:MM:SS[.fraction]Z or ±HH:MM offset)')

def _validate_qualifiers(link):
    q = link['qualifiers']
    if not isinstance(q, dict) or not q or q.keys() - {'sources', 'context', 'validity'}:
        raise KosError('link qualifiers must be a nonempty object containing only sources, context, or validity')
    if 'sources' in q and (not isinstance(q['sources'], list) or not all(nonempty(x) for x in q['sources'])):
        raise KosError('link qualifier sources must be a list of nonempty strings')
    if 'context' in q and not isinstance(q['context'], dict):
        raise KosError('link qualifier context must be an object')
    if 'validity' not in q:
        return
    if link['type'] in CONTROL_RELATIONS:
        raise KosError(f"{link['type']} links cannot have validity")
    v = q['validity']
    if not isinstance(v, dict) or not v or v.keys() - {'from', 'until'}:
        raise KosError('link validity must be a nonempty object containing only from or until')
    start = _relation_timestamp(v['from'], 'link validity.from') if 'from' in v else None
    end = _relation_timestamp(v['until'], 'link validity.until') if 'until' in v else None
    # Compare aware datetimes directly, even when converting to UTC would overflow.
    if start is not None and end is not None and start >= end:
        raise KosError('link validity requires from to precede until')

def _matches_at(link, at):
    if at is None:
        return True
    validity = link.get('qualifiers', {}).get('validity', {})
    return (
        ('from' not in validity or _relation_timestamp(validity['from'], 'link validity.from') <= at)
        and ('until' not in validity or at < _relation_timestamp(validity['until'], 'link validity.until'))
    )

def validate_atom(a):
    if not isinstance(a, dict):
        raise KosError('atom must be an object')
    check_id(a.get('id'))
    if type(a.get('schema_version')) is not int or a['schema_version'] != 1:
        raise KosError('unsupported schema_version')
    if type(a.get('revision')) is not int or a['revision'] < 1:
        raise KosError('revision must be a positive integer')
    for key in ('title', 'body', 'author', 'recorded_at'):
        if not nonempty(a.get(key)):
            raise KosError(f'{key} must be a nonempty string')
    try:
        stamp = datetime.fromisoformat(a['recorded_at'])
        if stamp.tzinfo is None: raise ValueError()
    except ValueError:
        raise KosError('recorded_at requires an offset-aware ISO timestamp') from None
    if a.get('kind') not in KINDS or a.get('status') not in STATUSES:
        raise KosError('invalid kind or epistemic status')
    if not isinstance(a.get('context'), dict):
        raise KosError('context must be an object')
    for key in ('tags', 'sources'):
        if not isinstance(a.get(key), list) or not all(nonempty(x) for x in a[key]):
            raise KosError(f'{key} must be a list of nonempty strings')
    if not isinstance(a.get('links'), list):
        raise KosError('links must be a list')
    for link in a['links']:
        if not isinstance(link, dict) or link.get('type') not in RELATIONS:
            raise KosError('invalid relationship')
        check_id(link.get('target'))
        if link['target'] == a['id']:
            raise KosError('self links are not allowed')
        if 'revision' in link and (type(link['revision']) is not int or link['revision'] < 1):
            raise KosError('link revision must be positive')
        if 'qualifiers' in link:
            _validate_qualifiers(link)
    if a['status'] == 'verified' and not a['sources'] and not any(l['type']=='derives_from' for l in a['links']):
        raise KosError('verified requires a source or derivation; validation is not proof')
    if a['kind'] == 'work':
        w = a.get('work')
        if not isinstance(w, dict) or w.get('state') not in WORK_STATES:
            raise KosError('work requires a valid state')
        if type(w.get('priority')) is not int or not 1 <= w['priority'] <= 5:
            raise KosError('work priority must be 1..5')
        if not isinstance(w.get('acceptance'), list) or not w['acceptance'] or not all(nonempty(x) for x in w['acceptance']):
            raise KosError('work requires acceptance criteria')
        if w['state'] in ('active','blocked','done') and not nonempty(w.get('owner')):
            raise KosError('work requires owner')
        if w['state'] == 'done' and (not nonempty(w.get('review')) or not nonempty(w.get('feedback'))):
            raise KosError('done work requires review and feedback')
    elif 'work' in a:
        raise KosError('work metadata only allowed for work atoms')
    try: canonical(a)
    except (ValueError, TypeError) as e: raise KosError(str(e)) from e
    return a

def atom(id, kind, title, body, *, author, status='reported', context=None, tags=(), sources=(), links=(), **extra):
    return validate_atom(dict(schema_version=1, id=id, revision=1, kind=kind, title=title, body=body,
        author=author, status=status, recorded_at=now(), context=context or {}, tags=list(tags), sources=list(sources), links=list(links), **extra))

class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.atoms = self.root / 'atoms'

    def history(self, id):
        check_id(id)
        directory = self.atoms / id
        out = []
        for path in sorted(directory.glob('*.json')):
            a = validate_atom(json.loads(path.read_text(encoding='utf-8')))
            if a['id'] != id or path.name != f"{a['revision']:08d}.json" or a['revision'] != len(out)+1:
                raise KosError(f'invalid revision sequence: {path}')
            out.append(a)
        return out

    def get(self, id, revision=None):
        h = self.history(id)
        if not h or (revision is not None and not 1 <= revision <= len(h)):
            raise KosError(f'unknown atom/revision: {id}@{revision or "latest"}')
        return h[-1] if revision is None else h[revision-1]

    def all(self):
        if not self.atoms.exists(): return []
        return [self.get(p.name) for p in sorted(self.atoms.iterdir()) if p.is_dir()]

    def _links(self, a):
        for link in a['links']:
            self.get(link['target'], link.get('revision'))

    def snapshot(self):
        try:
            return source_snapshot(self.atoms)
        except SnapshotError as e:
            raise KosError(str(e)) from e

    def _work_gate(self, a, *, publication=False):
        if a['kind'] != 'work' or a['work']['state'] != 'done': return
        passing = []
        for link in a['links']:
            if link['type'] != 'evaluates' or 'revision' not in link:
                continue
            evidence = self.get(link['target'], link['revision'])
            v = evidence['context'].get('verification')
            if (evidence['kind'] == 'evidence' and evidence['status'] == 'observed'
                and isinstance(v, dict) and v.get('exit_code') == 0 and v.get('work_id') == a['id']
                and any(l['type'] == 'evaluates' and l['target'] == a['id']
                        and l.get('revision') == a['revision'] - 1 for l in evidence['links'])):
                passing.append(v)
        if not passing:
            raise KosError('done work requires pinned passing verification evidence for this work item')
        if not publication:
            return  # Historical validation is structural, not a check of today's tree.
        digests = set()
        for v in passing:
            snapshot = v.get('source_snapshot')
            if type(v['exit_code']) is not int or not isinstance(snapshot, dict):
                continue
            before = snapshot.get('before')
            version = snapshot.get('version')
            if (type(version) is int and version == SNAPSHOT_VERSION and 'error' not in snapshot
                and isinstance(before, str) and SHA256.fullmatch(before) and before == snapshot.get('after')):
                digests.add(before)
        if not digests:
            raise KosError('done work requires passing verification with matching source snapshots; reverify')
        if self.snapshot() not in digests:
            raise KosError('source snapshot changed since verification; reverify')

    def put(self, a, *, expected_revision):
        validate_atom(a)
        h = self.history(a['id'])
        actual = len(h)
        if actual != expected_revision or a['revision'] != actual+1:
            raise KosError(f'revision conflict: expected {expected_revision}, actual {actual}')
        if h and a['kind'] != h[-1]['kind']:
            raise KosError('kind is immutable; create a new atom')
        if a['kind'] == 'work':
            new = a['work']['state']
            allowed = {'ready': {'ready','active'}, 'active': {'active','blocked','done'}, 'blocked': {'blocked','active'}, 'done': set()}
            if (not h and new!='ready') or (h and new not in allowed[h[-1]['work']['state']]):
                raise KosError('invalid work state transition')
        self._links(a)
        if a['kind']=='work' and a['work']['state']=='active':
            for l in a['links']:
                if l['type']=='depends_on':
                    dep=self.get(l['target'],l.get('revision'))
                    if dep['kind']=='work' and dep['work']['state']!='done':
                        raise KosError(f'unfinished dependency: {dep["id"]}')
        self._work_gate(a, publication=True)
        directory = self.atoms / a['id']; directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{a['revision']:08d}.json"
        # Publish only a complete file, without replacing an existing revision.
        fd, tmp = tempfile.mkstemp(prefix='.pending-', dir=directory)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(canonical(a)); f.flush(); os.fsync(f.fileno())
            try: os.link(tmp, target)
            except FileExistsError: raise KosError('concurrent revision conflict') from None
        finally:
            os.unlink(tmp)
        return a

    def revise(self, id, patch, *, expected_revision, author):
        old = self.get(id)
        if any(k in patch for k in ('id','kind','revision','schema_version','recorded_at','author')):
            raise KosError('patch contains immutable or managed fields')
        a = {**old, **patch, 'revision': expected_revision+1, 'author': author, 'recorded_at': now()}
        return self.put(a, expected_revision=expected_revision)

    def validate(self):
        count=0
        for a in self.all():
            history = self.history(a['id'])
            for version in history:
                self._links(version); self._work_gate(version); count+=1
            for prev, cur in zip(history, history[1:]):
                if prev['kind'] != cur['kind']: raise KosError('kind changed in history')
        return {'atoms': len(self.all()), 'revisions': count}

    def search(self, query='', kind=None, limit=20):
        if limit < 1: raise KosError('limit must be positive')
        terms = re.findall(r'\w+', query.casefold())
        matches=[]
        for a in self.all():
            if kind and a['kind']!=kind: continue
            title=' '.join([a['id'],a['title'],*a['tags']]).casefold()
            text=' '.join([title,a['body'],canonical(a['context'])]).casefold()
            score=sum(3*(t in title)+(t in text) for t in terms)
            if not terms or score: matches.append((score,a))
        return [a for _,a in sorted(matches,key=lambda p:(-p[0],p[1]['id']))[:limit]]

    def context(self, id, depth=1, limit=30, *, revision=None, at=None):
        if not 0 <= depth <= 4 or limit < 1: raise KosError('depth 0..4 and positive limit required')
        instant = _relation_timestamp(at, 'at') if at is not None else None
        check_id(id)
        all_atoms = self.all()
        latest_revisions = {a['id']: a['revision'] for a in all_atoms}

        def target_revision(link):
            return link.get('revision', latest_revisions.get(link['target']))

        if revision is None:
            revision = latest_revisions.get(id)
        q=[(self.get(id, revision),0)]
        seen=set(); result=[]
        while q and len(result)<limit:
            a,d=q.pop(0); key=(a['id'],a['revision'])
            if key in seen: continue
            seen.add(key); result.append({'distance':d,'atom':a})
            if d>=depth: continue
            for l in a['links']:
                if _matches_at(l, instant):
                    q.append((self.get(l['target'],target_revision(l)),d+1))
            for b in all_atoms:
                if any(l['target'] == a['id'] and target_revision(l) == a['revision']
                       and _matches_at(l, instant) for l in b['links']):
                    q.append((b,d+1))
        return {'root':id,'nodes':result,'truncated':any((a['id'],a['revision']) not in seen for a,_ in q)}

    def backlog(self):
        return sorted([a for a in self.all() if a['kind']=='work' and a['work']['state']!='done'],key=lambda a:(a['work']['priority'],a['id']))
