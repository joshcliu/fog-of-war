"""Restore historical Python opponent wrappers in an isolated source checkout."""
import hashlib
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(plan):
    root = ROOT/plan['opponentCheckout']
    root.mkdir(parents=True, exist_ok=False)
    archive = ROOT/plan['opponentArchive']
    assert sha(archive) == plan['opponentArchiveSha256']
    roster = json.loads((ROOT/plan['roster']).read_text())
    expected = roster['localProvenanceAudit']['filesSha256']
    seen = set()
    with tarfile.open(fileobj=io.BytesIO(archive.read_bytes()), mode='r:gz') as tar:
        for member in tar:
            assert member.isfile() and member.name in expected and member.name not in seen
            path = root/member.name
            assert path.resolve().is_relative_to(root.resolve())
            data = tar.extractfile(member).read()
            assert hashlib.sha256(data).hexdigest() == expected[member.name]
            path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
            seen.add(member.name)
    assert seen == set(expected)
    # Runtime artifacts are already frozen and separately hashed on Sketch5.
    # Only Python benchmark sources are relocated; flags and native artifacts
    # remain those recorded in the original roster.
    for name in ('results', '.build', 'vendor'):
        (root/name).symlink_to(ROOT/name, target_is_directory=True)
    return root


def verify(plan, hashes):
    root = ROOT/plan['opponentCheckout']
    for name, digest in hashes.items():
        path = root/name if name.startswith('benchmarks/') else ROOT/name
        assert sha(path) == digest, str(path)


def command_root(plan, name, spec):
    return ROOT/plan['opponentCheckout'] if name != 'candidate' and spec['kind'] == 'bounded-misty' else ROOT
