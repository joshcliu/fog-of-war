"""Copy sources and native runtime artifacts into an immutable experiment snapshot."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def freeze(destination, extra_assets=()):
    destination = destination.resolve()
    # Refuse a source/binary mismatch when several research workers share the
    # checkout. The immutable snapshot must describe the executable it contains.
    build = json.loads((ROOT/'reference/assets/obscuro-manifest.json').read_text())
    for name, digest in build['sourceSha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Native source changed after build: '+name)
    if hashlib.sha256((ROOT/'reference/assets/obscuro').read_bytes()).hexdigest() != build['binarySha256']:
        raise ValueError('Native executable does not match build manifest')
    extra_assets = [p.resolve() for p in extra_assets]
    reserved = {'obscuro', 'stockfish14', 'libfogbelief.so',
                'obscuro-manifest.json', 'native-manifest.json'}
    names = [p.name for p in extra_assets]
    if len(set(names)) != len(names) or reserved.intersection(names):
        raise ValueError('Duplicate or reserved extra asset name')
    if any(not p.is_file() for p in extra_assets):
        raise ValueError('Extra assets must be existing files')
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
    for source in extra_assets:
        shutil.copy2(source, assets / source.name)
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
    parser.add_argument('--extra-asset', type=Path, action='append', default=[])
    args = parser.parse_args()
    print(freeze(args.destination, args.extra_asset))
