"""Relocatable bootstrap for the unchanged frozen Misty v1 candidate.

Template only until the allowlisted payload is exported and remotely validated.
No dependency downloads, engine rebuild, strategy override, or silent fallback.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FLAGS = ('--bounded', '--king-guard', '--deadline-contract',
         '--coalesced-kluss', '--resolve-throughout')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, help='Explicit seed for deployment validation; entropy by default')
    parser.add_argument('--metrics', type=Path, help='Optional fresh telemetry path for deployment validation')
    parser.add_argument('--thp-child', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != 'linux' or sys.version_info[:2] != (3, 14):
        raise RuntimeError('This frozen payload requires Linux CPython 3.14')
    if not sys.flags.isolated or not sys.flags.no_site:
        raise RuntimeError('Launch through run.sh or Python -I -S -B')
    if args.seed is not None and not 0 <= args.seed < 2**64:
        raise ValueError('Seed must fit unsigned 64 bits')
    os.chdir(ROOT)
    thp = ROOT / 'benchmarks/misty_thp/launch.py'
    adapter = ROOT / 'benchmarks/misty_resolve_throughout/adapter.py'
    stockfish = ROOT / 'runtime/stockfish'
    site = ROOT / 'runtime/site-packages'
    for path in (thp, adapter, stockfish, site/'fow_rust/__init__.py',
                 site/'numpy/__init__.py', site/'chess/__init__.py', ROOT/'src/fow_bounded.py'):
        if not path.is_file():
            raise RuntimeError('Incomplete frozen payload: '+str(path.relative_to(ROOT)))
    if not args.thp_child:
        child = [sys.executable, '-I', '-S', '-B', str(Path(__file__).resolve()),
                 '--thp-child', *sys.argv[1:]]
        # Use the exact tested process-local launcher. Its prctl failure is fatal;
        # unsupported arena behavior is a deployment issue to investigate.
        os.execv(sys.executable, [sys.executable, '-I', '-S', '-B', str(thp),
                                  '--mode', 'off', '--', *child])
    helpers = runpy.run_path(str(thp), run_name='_misty_thp_verification')
    if helpers['state']() != 1:
        raise RuntimeError('Frozen process-local THP policy was not inherited')
    # -I -S prevents user/global site packages, .pth files and PYTHONPATH from
    # silently replacing the shipped NumPy/native/Python chess dependencies.
    sys.path[:0] = [str(ROOT), str(ROOT/'src'), str(site)]
    sys.dont_write_bytecode = True
    seed = args.seed if args.seed is not None else secrets.randbits(64)
    metrics = args.metrics.resolve() if args.metrics is not None else (
        Path(tempfile.mkdtemp(prefix='misty-v1-')) / 'decisions.jsonl')
    metrics.parent.mkdir(parents=True, exist_ok=True)
    with metrics.with_suffix('.launch.json').open('x') as handle:
        json.dump(dict(seed=seed, flags=list(FLAGS), python=sys.version,
                       isolated=True, globalSitePackages=False, thpDisabled=True), handle)
        handle.write('\n')
    sys.argv = [str(adapter), *FLAGS, '--seed', str(seed),
                '--stockfish', str(stockfish), '--metrics', str(metrics)]
    runpy.run_path(str(adapter), run_name='__main__')


if __name__ == '__main__':
    main()
