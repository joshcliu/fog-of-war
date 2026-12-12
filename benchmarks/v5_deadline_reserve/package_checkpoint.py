"""Produce the same complete checkpoint archive from verified Mac or Sketch5 inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT/'results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1'
ASSETS = ROOT/'results/sketch5-obscuro-overflow-arena-release-2026-11-18/assets'
ENTRY = ROOT/'submission/deadline_reserve_rc1'
NAME = 'fogitos-deadline-reserve-rc1.zip'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def build(output):
    manifest = json.loads((STUDY/'build.json').read_text())
    plan = json.loads((STUDY/'protocol.json').read_text())
    files = {name: ENTRY/name for name in ('launch.py','build.sh','README.md')}
    files.update({'run.sh':ROOT/'submission/obscuro_overflow/run.sh',
                  'thp_policy.py':ROOT/'submission/misty_v1_compatible/thp_policy.py',
                  'player.py':ROOT/'benchmarks/v5_deadline_reserve/player.py',
                  'bin/brain':STUDY/'brain','bin/stockfish14':ASSETS/'stockfish14',
                  'STOCKFISH-COPYING.txt':ENTRY/'STOCKFISH-COPYING.txt'})
    pins = {'bin/brain':manifest['binary'],'bin/stockfish14':plan['remoteHashes'][plan['stockfish']],
            'player.py':plan['hashes']['benchmarks/v5_deadline_reserve/player.py']}
    for name,sha in manifest['sources'].items():
        files['native/'+name] = STUDY/'sources'/name
        pins['native/'+name] = sha
    for name in ('Makefile','nn-3475407dc199.nnue','stockfish14-sources.tar.gz'):
        files['sources/stockfish14/'+name] = ASSETS/name
    data = {k:v.read_bytes() for k,v in files.items()}
    hashes = {k:digest(v) for k,v in data.items()}
    assert all(hashes[k]==v for k,v in pins.items())
    data['SHA256SUMS'] = ''.join(f'{hashes[k]}  {k}\n' for k in sorted(hashes)).encode()
    with tempfile.NamedTemporaryFile(dir=output.parent,delete=False) as f:
        temporary = Path(f.name)
    try:
        with ZipFile(temporary,'w') as z:
            for k,v in sorted(data.items()):
                info = ZipInfo(k,(2026,11,19,0,0,0))
                executable = k.startswith('bin/') or k.endswith('.sh')
                info.create_system = 3
                info.external_attr = (0o100755 if executable else 0o100644) << 16
                z.writestr(info,v)  # Stored gives identical bytes across zlib and OS versions.
        with ZipFile(temporary) as z:
            assert not z.testzip() and set(z.namelist()) == set(data)
        assert temporary.stat().st_size <= 128*1024**2
        result = digest(temporary.read_bytes())
        if output.exists():
            assert digest(output.read_bytes()) == result, 'Refusing to replace a different checkpoint'
        else:
            temporary.chmod(0o644)
            temporary.replace(output)
        return result
    finally:
        temporary.unlink(missing_ok=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'dist'/NAME)
    print(build(parser.parse_args().output))
