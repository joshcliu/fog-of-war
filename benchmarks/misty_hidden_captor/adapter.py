"""Separate, default-off hidden-captor emergency experiment."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--hidden-captor', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_king_shield/adapter.py'
    if not args.hidden_captor:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss', '--king-shield')
    if not all(flag in rest for flag in required):
        raise ValueError('Hidden captor requires the frozen idle-budget flags')
    if any(flag in rest for flag in ('--evidence-guard', '--shadow-belief')):
        raise ValueError('Hidden captor is an independent experiment')
    from benchmarks.misty_hidden_captor.controller import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, hidden_captor=True)
    sys.argv = [str(Path(parent.__file__)), *[v for v in rest
                if v not in ('--idle-belief-budget', '--private-emergency', '--king-shield')]]
    parent.main()


if __name__ == '__main__':
    main()
