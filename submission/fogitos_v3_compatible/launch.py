"""Fogitos v3: frozen Idle Budget plus the tested combined correctness repair.

Unlike the strict research bootstrap, this explicit deployment profile accepts
an unsupported initial THP query and records that no THP guarantee was obtained.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import secrets
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FLAGS = ('--bounded', '--king-guard', '--deadline-contract',
         '--coalesced-kluss', '--resolve-throughout', '--idle-belief-budget')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--metrics', type=Path)
    args = parser.parse_args()
    if sys.platform != 'linux' or sys.version_info[:2] != (3, 14):
        raise RuntimeError('This frozen payload requires Linux CPython 3.14')
    if not sys.flags.isolated or not sys.flags.no_site:
        raise RuntimeError('Launch through run.sh or Python -I -S -B')
    if args.seed is not None and not 0 <= args.seed < 2**64:
        raise ValueError('Seed must fit unsigned 64 bits')
    os.chdir(ROOT)
    adapter = ROOT/'benchmarks/misty_seed_once/adapter.py'
    stockfish = ROOT/'runtime/stockfish'
    site = ROOT/'runtime/site-packages'
    for path in (ROOT/'thp_policy.py', adapter, stockfish,
                 ROOT/'correctness/native/fow_rust/__init__.py', site/'numpy/__init__.py',
                 site/'chess/__init__.py', ROOT/'correctness/source/src/fow_bounded.py'):
        if not path.is_file():
            raise RuntimeError('Incomplete payload: '+str(path.relative_to(ROOT)))
    # Source archives are outside the installed Python tree. ZIP extraction
    # timestamps cannot establish build freshness; verify frozen content instead.
    package = json.loads((ROOT/'package-manifest.json').read_text())
    checked = []
    for name, item in package['files'].items():
        if name.startswith(('correctness/', 'sources/misty/fow_rust/')):
            path = (ROOT/name).resolve()
            if not path.is_relative_to(ROOT) or not path.is_file():
                raise RuntimeError('Invalid frozen engine path')
            with path.open('rb') as handle:
                digest = hashlib.file_digest(handle, 'sha256').hexdigest()
            if digest != item['sha256']:
                raise RuntimeError('Frozen engine content mismatch: '+name)
            checked.append(name)
    if not any(name.endswith('.so') for name in checked):
        raise RuntimeError('Native engine missing from integrity manifest')
    policy = runpy.run_path(str(ROOT/'thp_policy.py'), run_name='_deployment_thp')
    thp = policy['configure'](allow_unsupported=True)
    if not thp['supported']:
        print('Misty deployment: THP controls unsupported; disabled state unverified.',
              file=sys.stderr, flush=True)
    sys.path[:0] = [str(ROOT), str(ROOT/'correctness/source/src'), str(site)]
    sys.dont_write_bytecode = True
    seed = args.seed if args.seed is not None else secrets.randbits(64)
    metrics = args.metrics.resolve() if args.metrics is not None else (
        Path(tempfile.mkdtemp(prefix='fogitos-v3-'))/'decisions.jsonl')
    metrics.parent.mkdir(parents=True, exist_ok=True)
    if metrics.exists() or metrics.with_suffix('.startup.jsonl').exists():
        raise FileExistsError('Telemetry path is not fresh')
    with metrics.with_suffix('.launch.json').open('x') as handle:
        json.dump(dict(seed=seed, flags=list(FLAGS), python=sys.version,
                       isolated=True, globalSitePackages=False, thp=thp,
                       deploymentProfile='disable-if-supported-v1',
                       candidate='Fogitos v3 — combined correctness repair',
                       featureFlags=['FOW_EQ_SEED_ONCE=1','FOW_EQ_CF_REACH=1']), handle)
        handle.write('\n')
    sys.argv = [str(adapter), '--seed-once', '--correctness-plan',
                str(ROOT/'correctness-plan.json'), '--correctness-arm', 'combined',
                *FLAGS, '--seed', str(seed),
                '--stockfish', str(stockfish), '--metrics', str(metrics)]
    runpy.run_path(str(adapter), run_name='__main__')


if __name__ == '__main__':
    main()
