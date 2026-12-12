"""Relocated payload checks. No imports from the research checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--payload', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    root = a.payload.resolve()
    assert sys.platform == 'linux' and sys.version_info[:2] == (3, 14)
    assert sys.flags.isolated and sys.flags.no_site
    os.chdir('/tmp')
    os.environ.pop('PYTHONPATH', None)
    sys.path[:0] = [str(root), str(root/'src'), str(root/'runtime/site-packages')]
    manifest = json.loads((root/'package-manifest.json').read_text())
    for name, item in manifest['files'].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == item['sha256'], name
    thp = runpy.run_path(str(root/'thp_policy.py'))['configure'](allow_unsupported=True)
    import numpy, chess, fow_rust.fow_rust as native
    import fow_chess.engine_profile as profiles
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(root/'runtime/stockfish', enabled=True)
    import fow_bounded
    assert profiles.PROFILES['v1.6'].gadget_opening_plies == 0
    assert fow_bounded.budget(180., 2.) == 5.
    assert numpy.__version__ == '2.4.6' and chess.__version__ == '1.11.2'
    paths = {n: str(Path(m.__file__).resolve()) for n, m in
             [('numpy', numpy), ('chess', chess), ('native', native), ('profiles', profiles)]}
    assert all(Path(v).is_relative_to(root) for v in paths.values())
    assert Controller.__module__ == 'benchmarks.misty_idle_budget.policy'
    flags = runpy.run_path(str(root/'launch.py'))['FLAGS']
    assert list(flags) == manifest['flags']
    a.output.write_text(json.dumps(dict(passed=True, paths=paths, flags=list(flags),
        thp=thp, python=sys.version, numpy=numpy.__version__, chess=chess.__version__,
        nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
        isolated=True, repositoryImports=False, arenaValidated=False), indent=2)+'\n')


if __name__ == '__main__':
    main()
