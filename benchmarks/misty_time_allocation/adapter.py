"""Opt-in timing only; flag-off execs the unchanged frozen Idle Budget adapter."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--timing-profile', choices=('conservative', 'moderate', 'aggressive'))
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if args.timing_profile is None:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('Timing experiment requires frozen Idle Budget flags')
    from benchmarks.misty_time_allocation.policy import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, timing_profile=args.timing_profile)
    sys.argv = [parent.__file__, *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__':
    main()
