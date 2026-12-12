"""Package the tested shortcut checkpoint plus bounded diagnostic logging."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def export(plan, destination):
    source = ROOT / plan['parentArchive']
    assert sha(source.read_bytes()) == plan['parentSha256']
    data = {}
    with zipfile.ZipFile(source) as archive:
        old = json.loads(archive.read('package-manifest.json'))
        names = archive.namelist()
        assert len(names) == len(set(names))
        assert set(names) == set(old['files']) | {'package-manifest.json'}
        for item in archive.infolist():
            name = item.filename
            assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
            assert not stat.S_ISLNK(item.external_attr >> 16)
            if name == 'package-manifest.json':
                continue
            content = archive.read(name)
            assert sha(content) == old['files'][name]['sha256'], name
            data[name] = content
    tested = json.loads((ROOT / plan['testedProtocol']).read_text())
    for name, digest in tested['expectedFilesSha256'].items():
        if name in old['files']:
            assert old['files'][name]['sha256'] == digest, name
    for name in plan['shortcutFiles']:
        content = (ROOT/name).read_bytes()
        assert sha(content) == tested['expectedFilesSha256'][name], name
        data[name] = content
    data['arena_logging.py'] = (ROOT/'submission/fogitos_v5/arena_logging.py').read_bytes()
    launch = data['launch.py'].decode()
    assert launch.count("adapter = ROOT/'benchmarks/misty_seed_once/adapter.py'") == 1
    launch = launch.replace("adapter = ROOT/'benchmarks/misty_seed_once/adapter.py'",
        "adapter = ROOT/'benchmarks/misty_catastrophe_shortcircuit/combined_adapter.py'")
    launch = launch.replace("sys.argv = [str(adapter), '--seed-once'",
        "sys.argv = [str(adapter), '--catastrophe-shortcircuit', '--seed-once'")
    anchor = "    sys.argv = [str(adapter), '--catastrophe-shortcircuit'"
    assert launch.count(anchor) == 1
    launch = launch.replace(anchor,
        "    import faulthandler\n    faulthandler.enable(file=sys.stderr, all_threads=True)\n"
        "    import arena_logging\n"
        "    arena_logging.install(seed, hashlib.sha256((ROOT/'package-manifest.json').read_bytes()).hexdigest())\n" + anchor)
    launch = launch.replace('Fogitos v4', 'Fogitos v5').replace('fogitos-v4-', 'fogitos-v5-')
    data['launch.py'] = launch.encode()
    data['README.md'] = (data.get('README.md', b'') + b'\n\nFogitos v5 diagnostic checkpoint: tested combined correctness + fog EP repair + Idle Budget + catastrophe shortcut. '
        b'No failed terminal, sampling-order, recovery, or unfinished fusion experiment is included. '
        b'FOWTRACE stderr records contain bounded private diagnostics; arena retains a rolling tail. '
        b'Use scripts/decode_arena_log.py to decode. Full per-slice timings are summarized and oversized details explicitly omitted. '
        b'No default promotion or comprehensive strength claim. Arena assigns its own version number.\n')
    changes = {name:dict(before=old['files'].get(name, {}).get('sha256'), after=sha(content))
               for name, content in data.items() if old['files'].get(name, {}).get('sha256') != sha(content)}
    old.update(candidate='Fogitos v5 diagnostic checkpoint — combined correctness + Idle Budget + catastrophe shortcut',
        parentArchiveSha256=plan['parentSha256'], testedProtocol=plan['testedProtocol'],
        additionalReleaseFlags=['--catastrophe-shortcircuit'],
        diagnosticSchema='fogitos-diagnostics-v1', runtimeValidated=False, arenaValidated=False,
        files={name:dict(sha256=sha(content), bytes=len(content)) for name, content in data.items()})
    data['package-manifest.json'] = (json.dumps(old, indent=2)+'\n').encode()
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, content in sorted(data.items()):
            item = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = (0o100755 if name in ('run.sh', 'runtime/stockfish') else 0o100644) << 16
            archive.writestr(item, content)
    assert destination.stat().st_size < 128*1024**2
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        for name, content in data.items():
            assert archive.read(name) == content
    return dict(archive=str(destination), sha256=sha(destination.read_bytes()),
                changes=changes, nativeRebuilt=False, uploaded=False)
