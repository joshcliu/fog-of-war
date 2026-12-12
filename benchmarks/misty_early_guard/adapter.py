"""Default-off adapter; the parent source and runtime remain immutable."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--early-king-guard', action='store_true')
    args, rest = p.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not args.early_king_guard:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('Early king guard requires the frozen idle-budget flags')
    if any(flag in rest for flag in ('--shadow-belief', '--evidence-guard',
                                     '--private-emergency', '--king-shield', '--hidden-captor')):
        raise ValueError('Test the scheduling repair independently first')
    from benchmarks.misty_early_guard.controller import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, early_king_guard=True)
    sys.argv = [parent.__file__, *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__':
    main()
