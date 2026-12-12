"""Make an isolated Python overlay; reuse, never rebuild, the frozen native binary."""
import argparse
import ast
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from run_depth_eval import verify_files
from benchmarks.misty_bridge.install import sha
from benchmarks.misty_tree_refinement.patch import patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    parent = json.loads(args.parent.read_text())
    verify_files(parent)
    source = Path(parent['source'])
    assert parent['allocator'] == 'std::alloc::System'
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    overlay = out / 'source'
    shutil.copytree(source / 'src', overlay / 'src',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '*.egg-info'))
    original = {str(p.relative_to(overlay)): sha(p)
                for p in overlay.rglob('*') if p.is_file()}
    patch(overlay)
    changed = [name for name, digest in original.items() if sha(overlay / name) != digest]
    assert set(changed) == {'src/fow_bounded.py', 'src/fow_chess/cfr/gt_cfr.py'}
    for name in changed:
        ast.parse((overlay / name).read_text(), filename=name)
    files = dict(parent['expectedFilesSha256'])
    files.update({str(p.relative_to(ROOT)): sha(p)
                  for p in overlay.rglob('*') if p.is_file()})
    files.update({str(p.relative_to(ROOT)): sha(p)
                  for p in Path(__file__).parent.glob('*.py')})
    manifest = dict(parent, source=str(overlay), parentSource=str(source),
                    parentManifestSha256=sha(args.parent),
                    pythonOverlay=str(overlay / 'src'), changedFiles=changed,
                    nativeRebuilt=False, expectedFilesSha256=files)
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    verify_files(parent)
    print(json.dumps({'manifest': str(out / 'manifest.json'), 'changedFiles': changed,
                      'nativeRebuilt': False}), flush=True)


if __name__ == '__main__':
    main()
