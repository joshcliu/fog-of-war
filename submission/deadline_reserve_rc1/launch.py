"""Run the Fogitos Deadline + Reserve RC1 Linux checkpoint."""
import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import sys

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--metrics', help='Optional per-turn JSONL output for local analysis')
    args = parser.parse_args()
    seed = secrets.randbits(63) if args.seed is None else args.seed
    if not 0 <= seed < 2**63:
        parser.error('Expected a nonnegative signed 64-bit seed')
    policy = runpy.run_path(str(ROOT/'thp_policy.py'))['configure'](allow_unsupported=True)
    print(json.dumps(dict(checkpoint='deadline-reserve-rc1', seed=seed, thp=policy)),
          file=sys.stderr, flush=True)
    argv = [sys.executable, '-I', '-S', '-B', '-u', str(ROOT/'player.py'),
            '--role', 'candidate', '--brain', str(ROOT/'bin/brain'),
            '--engine', str(ROOT/'bin/stockfish14'), '--seed', str(seed)]
    if args.metrics:
        argv.extend(['--metrics', args.metrics])
    os.execv(sys.executable, argv)


if __name__ == '__main__':
    main()
