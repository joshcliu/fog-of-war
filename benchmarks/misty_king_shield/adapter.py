"""Separate, default-off private emergency king-shield experiment."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--king-shield', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_resilience/adapter.py'
    if not args.king_shield:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('King shield requires the frozen idle-budget flags')
    if any(flag in rest for flag in ('--evidence-guard', '--shadow-belief')):
        raise ValueError('King shield is an independent experiment')
    from benchmarks.misty_king_shield.controller import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, king_shield=True)
    sys.argv = [str(Path(parent.__file__)), *[v for v in rest
                if v not in ('--idle-belief-budget', '--private-emergency')]]
    parent.main()


if __name__ == '__main__':
    main()
