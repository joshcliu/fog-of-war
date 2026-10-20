"""Copy sources and native runtime artifacts into an immutable experiment snapshot."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def freeze(destination):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    for folder in ('agent', 'reference', 'research', 'benchmarks', 'native'):
        (destination / folder).mkdir()
        for source in (ROOT / folder).iterdir():
            if source.suffix in ('.py', '.cpp', '.hpp'):
                shutil.copy2(source, destination / folder / source.name)
    assets = destination / 'reference/assets'
    assets.mkdir()
    for name in ('obscuro', 'stockfish14', 'libfogbelief.so',
                 'obscuro-manifest.json', 'native-manifest.json'):
        shutil.copy2(ROOT / 'reference/assets' / name, assets / name)
    metadata = {
        'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'dirty': bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT, text=True).strip()),
        'files': {str(p.relative_to(destination)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in destination.rglob('*') if p.is_file()},
    }
    (destination / 'snapshot.json').write_text(json.dumps(metadata, indent=2) + '\n')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destination', type=Path)
    print(freeze(parser.parse_args().destination))
