"""Experimental adapter; absence of the flag delegates to the unchanged parent."""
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
    parser.add_argument('--native-exchange', action='store_true')
    parser.add_argument('--exchange-library', type=Path)
    args, rest = parser.parse_known_args()
    if not args.native_exchange:
        if args.exchange_library is not None:
            raise ValueError('Library provided without native-exchange flag')
        parent = ROOT/'benchmarks/misty_idle_budget/adapter.py'
        os.execv(sys.executable, [sys.executable, str(parent), *rest])
    if not args.exchange_library or not all(flag in rest for flag in REQUIRED):
        raise ValueError('Native exchange requires frozen Idle Budget flags and a library')
    from benchmarks.misty_native_exchange.policy import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, native_exchange=True,
                              exchange_library=str(args.exchange_library.resolve()))
    sys.argv = [parent.__file__, *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__':
    main()
