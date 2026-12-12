"""Freeze the two measured Linux engines behind the submitted player's protocol."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from benchmarks.v8_sighting_preparation.package import PARENT, ROOT, sha

HERE = Path(__file__).resolve().parent
WHITE = ROOT / 'results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1'
WHITE_SHA = 'f0039474408c5f118814e29e756dbd4071aa0e915dd109148e381b6ff07f754e'
BLACK_SHA = 'f253d6e9378dfbeb793df64a7360a7a73a973561a93a057119758abdfe5b4623'
NAME = 'fogitos-v8-white-sighting-rc2.zip'


def build(parent, target):
    if sha(parent.read_bytes()) != PARENT:
        raise ValueError('Wrong v7 archive')
    with ZipFile(parent) as z:
        files = {name: z.read(name) for name in z.namelist() if name != 'SHA256SUMS'}
    files['bin/brain-black'] = files['bin/brain']
    files['bin/brain-white'] = (WHITE / 'brain').read_bytes()
    receipt = json.loads((WHITE / 'build.json').read_text())
    if (sha(files['bin/brain-black']) != BLACK_SHA or sha(files['bin/brain-white']) != WHITE_SHA
            or receipt['brain'] != WHITE_SHA):
        raise ValueError('Frozen engine mismatch')
    for name, expected in receipt['sources'].items():
        raw = (WHITE / 'sources' / name).read_bytes()
        if sha(raw) != expected:
            raise ValueError(name)
        files['native-white/' + name] = raw
    files['bin/brain'] = (HERE / 'route.sh').read_bytes()
    anchor = b'chmod +x bin/brain bin/stockfish14 run.sh'
    if files['build.sh'].count(anchor) != 1:
        raise ValueError('Unexpected v7 build script')
    files['build.sh'] = files['build.sh'].replace(anchor, anchor + b' bin/brain-white bin/brain-black')
    if files['launch.py'].count(b'checkpoint="fogitos-tactical32"') != 1:
        raise ValueError('Unexpected v7 launcher')
    files['launch.py'] = files['launch.py'].replace(b'checkpoint="fogitos-tactical32"', b'checkpoint="white-sighting-rc2"')
    files['README.md'] = ((HERE / 'player.md').read_bytes() + b'\n\n' + files['README.md'])
    files['SHA256SUMS'] = ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(files.items())).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        archive = Path(tmp) / NAME
        with ZipFile(archive, 'w') as z:
            for name, raw in sorted(files.items()):
                info = ZipInfo(name, (2026,11,24,0,0,0))
                info.create_system = 3
                info.external_attr = (0o100755 if name.startswith('bin/') or name.endswith('.sh') else 0o100644) << 16
                z.writestr(info, raw)
        with ZipFile(archive) as z:
            assert z.testzip() is None and sum(f.file_size for f in z.infolist()) <= 512*1024**2
        assert archive.stat().st_size <= 128*1024**2
        digest = sha(archive.read_bytes())
        if target.exists():
            if sha(target.read_bytes()) != digest:
                raise FileExistsError(target)
        else:
            archive.replace(target)
    return digest
