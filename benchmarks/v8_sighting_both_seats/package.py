"""Apply the frozen RC3 search to the actual seat supplied in the handshake."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from benchmarks.v8_color_sighting.package import sha
from benchmarks.v8_sighting_refinement import register as rc3

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'results' / rc3.JOB / 'fogitos-v8-sighting-refinement-rc3.zip'
SOURCE_SHA = '767b08719c54dbf210de1c3fc6157f47f45f4cbf4fb0ae312d519499c7c58657'
WORKER_SHA = 'a5554bf31ba04ebf24c99378a2d26c47d7afda4efd802151dea346d225b4fa8f'
NAMES = dict(candidate='fogitos-v8-rc3-both-seats.zip', parent='fogitos-v8-sighting-both-seats-control.zip')


def build(arm, directory):
    target = directory / NAMES[arm]
    if sha(SOURCE.read_bytes()) != SOURCE_SHA:
        raise ValueError('Unexpected frozen RC3 archive')
    with ZipFile(SOURCE) as archive:
        files = {n:archive.read(n) for n in archive.namelist() if n!='SHA256SUMS'}
    if sha(files['bin/brain-white']) != WORKER_SHA:
        raise ValueError('Unexpected frozen search worker')
    # Keep the name from RC3 for the binary. Its second argument is the real seat.
    treatment = ('export FOGITOS_SIGHTING_REFINEMENT=1' if arm=='candidate'
                 else 'unset FOGITOS_SIGHTING_REFINEMENT')
    files['bin/brain'] = f'''#!/bin/sh
set -eu
case "$2" in
    w|b) ;;
    *) echo "Unknown seat: $2" >&2; exit 2 ;;
esac
export FOGITOS_EXACT_BELIEF=1 FOGITOS_PRICE_SIGHTING=1
{treatment}
exec "${{0%/*}}/brain-white" "$@"
'''.encode()
    label = NAMES[arm].removesuffix('.zip')
    marker = b'checkpoint="sighting-refinement-rc3"'
    if files['launch.py'].count(marker)!=1:
        raise ValueError('Unknown launcher')
    files['launch.py'] = files['launch.py'].replace(marker,f'checkpoint="{label}"'.encode())
    desc = ('uses the quarter-second conditional refinement' if arm=='candidate' else 'disables conditional refinement')
    files['README.md'] = (f'# {label}\n\nBoth player colors run the frozen RC3 search worker on their actual seat. This package {desc}.\n\n'
                           + 'Run bash build.sh to verify the package and bash run.sh to play the arena protocol.\n').encode()
    files['SHA256SUMS'] = ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(files.items())).encode()
    directory.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=directory) as scratch:
        path=Path(scratch)/target.name
        with ZipFile(path,'x') as archive:
            for name, value in sorted(files.items()):
                info=ZipInfo(name,(2026,11,25,0,0,0))
                info.create_system=3
                info.external_attr=(0o100755 if name.startswith('bin/') or name.endswith('.sh') else 0o100644)<<16
                archive.writestr(info,value)
        with ZipFile(path) as archive:
            assert archive.testzip() is None and sum(f.file_size for f in archive.infolist())<=512*1024**2
        assert path.stat().st_size<=128*1024**2
        digest=sha(path.read_bytes())
        if target.exists():
            if sha(target.read_bytes())!=digest: raise FileExistsError(target)
        else:
            path.replace(target)
    return digest
