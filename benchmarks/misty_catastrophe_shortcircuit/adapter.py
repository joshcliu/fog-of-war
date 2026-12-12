"""Opt-in Idle Budget descendant; no other experimental feature is enabled."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
REQUIRED = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
            '--king-guard', '--deadline-contract', '--coalesced-kluss')


def main():
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument('--catastrophe-shortcircuit', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not args.catastrophe_shortcircuit:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    if not all(flag in rest for flag in REQUIRED):
        raise ValueError('Catastrophe shortcut requires frozen Idle Budget flags')
    from benchmarks.misty_catastrophe_shortcircuit.policy import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, catastrophe_shortcircuit=True)
    sys.argv = [parent.__file__, *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__':
    main()
