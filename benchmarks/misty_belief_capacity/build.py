"""Copy the frozen crate and change only its capacity admission bound."""
import argparse
import json
from pathlib import Path
import shutil
import zipfile


def prepare(plan):
    root = Path(__file__).resolve().parents[2]
    source, build = root/plan['nativeSource'], root/plan['build']
    build.mkdir(parents=True, exist_ok=False)
    crate = build/'crate'
    shutil.copytree(source, crate, ignore=shutil.ignore_patterns('target', '__pycache__'))
    path = crate/'src/bounded.rs'
    old = 'if capacity==0 || capacity>262144 || fens.len()>262144 {'
    new = 'if capacity==0 || capacity>1048576 || fens.len()>262144 {'
    text = path.read_text()
    assert text.count(old) == 1
    path.write_text(text.replace(old, new))
    changed = [str(p.relative_to(source)) for p in source.rglob('*')
               if p.is_file() and 'target' not in p.relative_to(source).parts
               and p.read_bytes() != (crate/p.relative_to(source)).read_bytes()]
    assert changed == ['src/bounded.rs'], changed
    return changed


def unpack(build):
    wheels = list((build/'wheels').glob('*.whl'))
    assert len(wheels) == 1
    destination = build/'native'
    destination.mkdir(exist_ok=False)
    with zipfile.ZipFile(wheels[0]) as archive:
        for name in archive.namelist():
            target = destination/name
            assert target.resolve().is_relative_to(destination.resolve())
        archive.extractall(destination)
    assert len(list(destination.rglob('*.so'))) == 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps({'changed': prepare(json.loads(args.plan.read_text()))}))
