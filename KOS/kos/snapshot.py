"""Versioned fingerprint of the local KOS source tree."""
import hashlib
import json
import stat
from fnmatch import fnmatchcase
from pathlib import Path

VERSION = 2
DIRECTORIES = ('kos', 'tests', 'benchmarks', 'docs', '.github', '.opencode')
FILES = ('Makefile', 'pyproject.toml', 'uv.lock', 'README.md', 'AGENTS.md', 'opencode.json', '.gitignore')
MARKERS = {'kos/__main__.py', 'pyproject.toml'}
GENERATED = (
    '.git', '__pycache__', '*.py[cod]', '.venv', 'venv', '*.egg-info',
    'build', 'dist', '.pytest_cache', '.mypy_cache', '.ruff_cache', '.tox',
    '.nox', '.coverage', '.coverage.*', 'htmlcov', 'node_modules',
)
SECRETS = (
    '.env', '.env.*', '*.env', '*.pem', '*.key', '*.p12', '*.pfx',
    '.netrc', '.npmrc', '.pypirc', 'credentials.json', 'secrets.json',
    'id_rsa', 'id_ed25519',
)


class SnapshotError(ValueError):
    pass


def source_snapshot(atoms, *, project=None):
    """Hash sorted (relative path, file SHA-256) pairs below the project cwd."""
    try:
        root = Path.cwd() if project is None else Path(project).resolve()
        # Account for an atom store reached through an alias, without following
        # symlinks in the source walk itself.
        atom_paths = {Path(atoms).absolute(), Path(atoms).resolve()}
    except (OSError, RuntimeError) as e:
        raise SnapshotError('cannot locate source project or atom store') from e

    pairs = []
    pending = [(root / name, 'file') for name in FILES]
    pending.extend((root / name, 'directory') for name in DIRECTORIES)
    while pending:
        path, top = pending.pop()
        if path in atom_paths or any(fnmatchcase(path.name, p) for p in GENERATED) or any(
            fnmatchcase(path.name.lower(), p) for p in SECRETS
        ):
            continue
        relative = path.relative_to(root).as_posix()
        try:
            mode = path.lstat().st_mode
        except FileNotFoundError as e:
            if top is not None:
                continue  # Optional top-level entries may not exist.
            raise SnapshotError(f'source snapshot entry disappeared: {relative!r}') from e
        except OSError as e:
            raise SnapshotError(f'cannot inspect source snapshot entry: {relative!r}') from e
        try:
            if stat.S_ISDIR(mode) and top != 'file':
                pending.extend((child, None) for child in path.iterdir())
            elif stat.S_ISREG(mode) and top != 'directory':
                with path.open('rb') as f:
                    pairs.append((relative, hashlib.file_digest(f, 'sha256').hexdigest()))
            else:
                raise SnapshotError(f'unexpected source snapshot entry type: {relative!r}')
        except OSError as e:
            raise SnapshotError(f'cannot read source snapshot entry: {relative!r}') from e

    if not MARKERS.issubset(path for path, _ in pairs):
        raise SnapshotError('source snapshot requires the KOS project cwd (kos/__main__.py and pyproject.toml)')
    manifest = json.dumps(sorted(pairs), ensure_ascii=True, separators=(',', ':')).encode('ascii')
    return hashlib.sha256(manifest).hexdigest()
