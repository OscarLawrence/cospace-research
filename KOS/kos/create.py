"""Guided CLI authoring; the store owns validation and publication."""

import json
import re
import sys
import uuid
from pathlib import Path

from .store import KINDS, STATUSES, KosError, atom, canonical


def add_create_parser(subparsers):
    parser = subparsers.add_parser('create', help='create an atom from author-supplied fields')
    parser.add_argument('kind', choices=sorted(KINDS))
    parser.add_argument('--title', required=True)
    parser.add_argument('--author', required=True)
    body = parser.add_mutually_exclusive_group(required=True)
    body.add_argument('--body', help='inline body text')
    body.add_argument('--body-file', metavar='PATH_OR_DASH', help='UTF-8 body file, or - for stdin')
    parser.add_argument('--id', help='stable ID (default: generated UUID-based ID)')
    parser.add_argument('--status', choices=sorted(STATUSES), default='reported')
    parser.add_argument('--context', metavar='JSON_OBJECT', default='{}')
    parser.add_argument('--tag', action='append', default=[])
    parser.add_argument('--source', action='append', default=[])
    parser.add_argument('--link', metavar='RELATION:ID[@REV]', action='append', default=[])
    parser.add_argument('--priority', type=int, help='work only: priority 1..5')
    parser.add_argument('--accept', metavar='CRITERION', action='append', default=[],
                        help='work only: acceptance criterion (repeatable)')


def _link(value):
    relation, colon, reference = value.partition(':')
    target, at, revision = reference.partition('@')
    if not colon or not relation or not target:
        raise KosError('link must be RELATION:ID[@REV]')
    link = {'type': relation, 'target': target}
    if at:
        if not re.fullmatch(r'[0-9]+', revision) or (pin := int(revision)) < 1:
            raise KosError('link revision must be a positive decimal integer')
        link['revision'] = pin
    return link


def _title_key(title):
    return ' '.join(title.casefold().split())


def create(store, args):
    context = json.loads(args.context)
    if not isinstance(context, dict):
        raise KosError('context must be a JSON object')
    if 'verification' in context:
        raise KosError('context.verification is reserved; use kos verify')

    extra = {}
    if args.kind == 'work':
        if args.priority is None or not args.accept:
            raise KosError('work requires --priority and at least one --accept')
        extra['work'] = {'state': 'ready', 'priority': args.priority, 'acceptance': args.accept}
    elif args.priority is not None or args.accept:
        raise KosError('--priority and --accept are only for work')

    body = args.body
    if body is None:
        data = sys.stdin.buffer.read() if args.body_file == '-' else Path(args.body_file).read_bytes()
        body = data.decode('utf-8')
    atom_id = args.id
    if atom_id is None:
        prefix = {'work': 'W-', 'evidence': 'E-'}.get(args.kind, 'A-')
        atom_id = prefix + uuid.uuid4().hex
    candidate = atom(atom_id, args.kind, args.title, body, author=args.author,
                     status=args.status, context=context, tags=args.tag, sources=args.source,
                     links=[_link(value) for value in args.link], **extra)
    # Reject unpaired surrogates (e.g. escaped JSON input) before put can create a directory.
    canonical(candidate).encode('utf-8')
    title_key = _title_key(candidate['title'])
    matches = sorted((a['id'], a['revision']) for a in store.all()
                     if a['id'] != atom_id and a['kind'] == args.kind
                     and _title_key(a['title']) == title_key)[:3]
    saved = store.put(candidate, expected_revision=0)
    if matches:
        refs = ', '.join(f'{id}@{revision}' for id, revision in matches)
        print(f'kos: possible duplicate titles: {refs}', file=sys.stderr)
    return saved
