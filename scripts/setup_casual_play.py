"""User-approved Mac-only casual copy; never alters Linux/frozen artifacts."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'results/sketch5-anytime-search-2026-10-27/candidate'
OUTPUT = ROOT / 'results/casual-play-mac-2026-10-27'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if sys.platform != 'darwin':
        raise RuntimeError('This separate casual build is for the user-authorized Mac exception')
    os.nice(10)
    OUTPUT.mkdir(exist_ok=False)
    locked = json.loads((SOURCE.parent / 'locked-artifacts.json').read_text())['expectedFilesSha256']
    for p in (SOURCE / 'native').glob('*'):
        if p.is_file() and sha(p) != locked[str(p.relative_to(ROOT))]:
            raise RuntimeError('Frozen source mismatch: ' + p.name)
    shutil.copytree(SOURCE / 'native', OUTPUT / 'native')
    def run(args):
        subprocess.run(list(map(str, args)), cwd=ROOT, check=True)
    run(['c++', '-std=c++17', '-O3', '-DNDEBUG', '-pthread', OUTPUT / 'native/obscuro.cpp', '-o', OUTPUT / 'obscuro'])
    run(['c++', '-std=c++17', '-O2', '-pthread', '-I', OUTPUT / 'native', ROOT / 'benchmarks/anytime_search/tests.cpp', '-o', OUTPUT / 'anytime-tests'])
    run([OUTPUT / 'anytime-tests'])
    run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_human_play.py', '-v'])
    engine = ROOT / 'reference/assets/stockfish14'
    manifest = {'purpose': 'Human casual play only; not research strength evidence',
        'source': str(SOURCE.relative_to(ROOT)), 'sourceSha256': {
            str(p.relative_to(OUTPUT)): sha(p) for p in (OUTPUT / 'native').glob('*') if p.is_file()},
        'platform': 'Mac', 'binarySha256': sha(OUTPUT / 'obscuro'),
        'engine': str(engine.relative_to(ROOT)), 'engineSha256': sha(engine),
        'authorization': 'User explicitly approved a separate local Mac build while Sketch5 evaluation runs.'}
    (OUTPUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('Casual Mac build and checks passed:', OUTPUT, flush=True)


if __name__ == '__main__':
    main()
