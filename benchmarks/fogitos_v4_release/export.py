"""Versioned repair of verified submission archives, under the compute lock."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[2]


def digest(data):return hashlib.sha256(data).hexdigest()


def export(source, destination):
    source, destination = Path(source), Path(destination)
    provenance, data = {}, {}
    with zipfile.ZipFile(source) as archive:
        old = json.loads(archive.read('package-manifest.json'))
        assert set(archive.namelist()) == set(old['files']) | {'package-manifest.json'}
        assert len(archive.namelist()) == len(set(archive.namelist()))
        for item in archive.infolist():
            name = item.filename
            assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
            assert not stat.S_ISLNK(item.external_attr >> 16)
            if name == 'package-manifest.json':continue
            content = archive.read(name)
            assert digest(content) == old['files'][name]['sha256'], name
            data[name] = content
    patched_rules = []
    for name in data:
        if name.endswith('/fow_chess/rules.py'):
            text = data[name].decode()
            old_text = '    def root_fen(self, board: Any) -> str:\n        return board.fen()'
            assert text.count(old_text) == 1, name
            data[name] = text.replace(old_text, old_text.replace('board.fen()', 'board.fen(en_passant="xfen")')).encode()
            patched_rules.append(name)
    assert patched_rules, 'No expected Misty search boundary found'
    for name in list(data):
        if name.startswith('benchmarks/misty_') and name.endswith('/adapter.py'):
            current = ROOT/name
            if current.is_file() and ('misty_fog_rules' in current.read_text()):
                data[name] = current.read_bytes()
    helper = 'benchmarks/misty_fog_rules/repair.py'
    data[helper] = (ROOT/helper).read_bytes()
    if 'launch.py' in data:
        data['launch.py'] = data['launch.py'].replace(b'Fogitos v3', b'Fogitos v4').replace(b'fogitos-v3-', b'fogitos-v4-')
    data['README.md'] = (data.get('README.md', b'') + b'\n\nEP correctness repair (2026-11-05): search roots preserve fog-legal en passant; '
        b'deadline controller contains the specific information-set consistency error, discards the invalid tree, '
        b'and logs a current legally valid emergency. Prior artifacts remain frozen. This repair is not a strength claim.\n')
    for name, content in data.items():
        before = old['files'].get(name)
        if before is None or before['sha256'] != digest(content):
            provenance[name] = {'beforeSha256': before['sha256'] if before else None, 'afterSha256': digest(content)}
    old.update(candidate='Fogitos v4 — Fog EP correctness repair' if 'correctness-plan.json' in data else old['candidate']+' — Fog EP repair',
        parentArchiveSha256=digest(source.read_bytes()), repair='fog-ep-and-infoset-containment-v1',
        runtimeValidated=False, arenaValidated=False, files={n:{'sha256':digest(v),'bytes':len(v)} for n,v in data.items()})
    data['package-manifest.json'] = (json.dumps(old,indent=2)+'\n').encode()
    destination.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(destination,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name, content in sorted(data.items()):
            item = zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED
            item.external_attr=(0o100755 if name in ('run.sh','runtime/stockfish') else 0o100644)<<16
            archive.writestr(item,content)
    assert destination.stat().st_size < 128*1024**2
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
        for name, content in data.items():assert archive.read(name)==content
    return dict(parent=str(source),archive=str(destination),sha256=digest(destination.read_bytes()),
                rules=patched_rules,changes=provenance,nativeRebuilt=False,arenaUploaded=False)
