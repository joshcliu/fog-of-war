"""The V2 sampler is a distinct default-off candidate, never an in-place patch."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--balanced-search-roots-v2', action='store_true')
    a, rest = p.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not a.balanced_search_roots_v2:
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('V2 balanced roots requires the frozen idle-budget flags')
    if any(flag in rest for flag in ('--balanced-search-roots', '--early-king-guard', '--private-emergency',
                                     '--king-shield', '--hidden-captor', '--shadow-belief', '--evidence-guard')):
        raise ValueError('Test V2 independently first')
    from benchmarks.misty_balanced_roots_v2.controller import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, balanced_search_roots=True)
    sys.argv = [parent.__file__, *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__': main()
