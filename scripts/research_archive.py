"""Archive/restore research evidence without running bots or changing source snapshots.

This is a byte-preserving handoff of locally fetched evidence, not a new scientific
validation. Generated executables, weights and large belief dumps remain outside Git.
"""
from __future__ import annotations
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / 'benchmarks/studies/repository-handoff-2026-10-27.json.gz'
SCHEMA = 'fog-research-handoff-v2'
TEXT = {'.py', '.cpp', '.hpp', '.h', '.rs', '.sh', '.json', '.jsonl', '.md',
        '.txt', '.csv', '.model', '.patch', '.log', '.stdout', '.stderr', '.yml', '.yaml'}
MAX_FILE = 2 * 1024 * 1024
SECRET = re.compile(
    rb'-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----|'
    rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})|'
    rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{30,}|Bearer [A-Za-z0-9_.-]{24,}|'
    rb'''(?i:["']?(?:password|access_token|refresh_token|api_key|token)["']?\s*[:=]\s*["'][A-Za-z0-9_./+=-]{20,}["'])''')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def safe_name(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or not p.parts or p.parts[0] != 'results' or str(p) != name:
        raise ValueError('Unsafe archive path: ' + name)
    return p


def exclusion(path):
    parts = path.relative_to(ROOT).parts
    if path.is_symlink():
        return 'symlink; not followed'
    if any(p.startswith('.') or 'token' in p.lower() or p == '__pycache__' for p in parts):
        return 'private/local/cache path'
    if path.name in ('remote-status.json', 'arena-v1-upload.json') or 'remote-jobs' in parts:
        return 'operational status; not experiment evidence'
    if path.stat().st_size > MAX_FILE:
        return 'large generated file (over 2 MiB); retain original artifact storage'
    if path.suffix not in TEXT and not path.name.endswith('.json.gz'):
        return 'binary/runtime/weight or unsupported generated format'
    return None


def pack(output):
    files, blobs, omitted = {}, {}, {}
    for path in sorted((ROOT / 'results').rglob('*')):
        if not path.is_file() and not path.is_symlink():
            continue
        name = str(path.relative_to(ROOT))
        reason = exclusion(path)
        if reason:
            omitted[name] = {'reason': reason}
            if not path.is_symlink():
                omitted[name]['bytes'] = path.stat().st_size
            continue
        before = path.stat()
        data = path.read_bytes()
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('Evidence changed during packaging: ' + name)
        decoded = gzip.decompress(data) if name.endswith('.json.gz') else data
        decoded.decode('utf-8')  # No disguised binaries in the text allowlist.
        if SECRET.search(decoded):
            raise ValueError('Possible credential; review privately before archiving: ' + name)
        digest = sha(data)
        files[name] = {'sha256': digest, 'bytes': len(data)}
        blobs.setdefault(digest, base64.b64encode(data).decode('ascii'))
    # Shard blobs so no individual Git object approaches hosting size limits.
    # Exact-byte deduplication applies across the entire archive, not just a shard.
    shard_dir = output.parent / output.name.removesuffix('.json.gz')
    shard_dir.mkdir(parents=True, exist_ok=True)
    chunks, batch, batch_bytes = [], {}, 0
    def flush():
        nonlocal batch, batch_bytes
        if not batch:
            return
        content = gzip.compress(json.dumps(batch, sort_keys=True, separators=(',', ':')).encode(), mtime=0)
        name = f'part-{len(chunks):03d}.json.gz'
        (shard_dir / name).write_bytes(content)
        chunks.append({'path': shard_dir.name + '/' + name, 'sha256': sha(content), 'bytes': len(content)})
        batch, batch_bytes = {}, 0
    for digest, data in sorted(blobs.items()):
        if batch_bytes + len(data) > 16 * 1024 * 1024:
            flush()
        batch[digest] = data
        batch_bytes += len(data)
    flush()
    payload = {'schema': SCHEMA, 'files': files, 'chunks': chunks}
    encoded = gzip.compress(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode(), mtime=0)
    summary = {
        'schema': SCHEMA, 'archive': output.name, 'sha256': sha(encoded), 'bytes': len(encoded),
        'archivedFiles': len(files), 'uniqueBlobs': len(blobs),
        'chunks': chunks, 'totalArchiveBytes': len(encoded) + sum(c['bytes'] for c in chunks),
        'uncompressedFileBytes': sum(v['bytes'] for v in files.values()),
        'qualification': 'Exact locally fetched bytes, including partial and failed runs. Packaging does not validate scores, freshness or runtime provenance. No binaries or weights.',
        'files': files, 'omittedFiles': omitted,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded)
    output.with_suffix('').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps({k: summary[k] for k in ('archive', 'totalArchiveBytes', 'archivedFiles', 'uniqueBlobs')}, indent=2))


def checked_archive(path):
    data = path.read_bytes()
    manifest = json.loads(path.with_suffix('').read_text())
    if sha(data) != manifest['sha256']:
        raise ValueError('Archive hash mismatch')
    archive = json.loads(gzip.decompress(data))
    if archive['schema'] != SCHEMA or archive['files'] != manifest['files']:
        raise ValueError('Archive schema/index mismatch')
    blobs = {}
    if archive['chunks'] != manifest['chunks']:
        raise ValueError('Chunk manifest mismatch')
    for chunk in archive['chunks']:
        name = PurePosixPath(chunk['path'])
        if name.is_absolute() or '..' in name.parts:
            raise ValueError('Unsafe chunk path')
        packed = (path.parent / str(name)).read_bytes()
        if sha(packed) != chunk['sha256'] or len(packed) != chunk['bytes']:
            raise ValueError('Chunk hash mismatch: ' + str(name))
        for digest, text in json.loads(gzip.decompress(packed)).items():
            blob = base64.b64decode(text, validate=True)
            if sha(blob) != digest:
                raise ValueError('Blob hash mismatch: ' + digest)
            blobs[digest] = blob
    for name, entry in archive['files'].items():
        safe_name(name)
        if len(blobs[entry['sha256']]) != entry['bytes']:
            raise ValueError('File size mismatch: ' + name)
    return archive['files'], blobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['pack', 'check', 'restore'])
    parser.add_argument('--archive', type=Path, default=DEFAULT)
    parser.add_argument('--destination', type=Path, default=ROOT,
                        help='Restore root; archive members are confined to its results/ directory')
    parser.add_argument('--prefix', default='results/', help='Restore only this results/ path prefix')
    args = parser.parse_args()
    if args.action == 'pack':
        pack(args.archive)
        return
    files, blobs = checked_archive(args.archive)
    if args.action == 'check':
        print(json.dumps({'verifiedFiles': len(files), 'verifiedBlobs': len(blobs)}))
        return
    safe_name(args.prefix.rstrip('/'))
    destination = args.destination.resolve()
    pending = []
    for name, entry in files.items():
        if name != args.prefix.rstrip('/') and not name.startswith(args.prefix.rstrip('/') + '/'):
            continue
        target = destination / name
        if not target.resolve().is_relative_to(destination):
            raise ValueError('Restore path escapes destination: ' + name)
        if target.is_symlink():
            raise ValueError('Refusing symlink destination: ' + name)
        if target.exists():
            if not target.is_file() or sha(target.read_bytes()) != entry['sha256']:
                raise ValueError('Existing evidence differs; use a separate destination: ' + name)
            continue
        pending.append((target, blobs[entry['sha256']]))
    # Check every conflict before writing anything; never overwrite partial results.
    for target, data in pending:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(data)
    print(json.dumps({'restoredFiles': len(pending), 'destination': str(destination)}))


if __name__ == '__main__':
    main()
