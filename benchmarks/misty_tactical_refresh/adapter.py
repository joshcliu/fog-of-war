"""Explicit B/AB opt-in; original parent and running A adapters are unchanged."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    p.add_argument('--tactical-refresh',action='store_true')
    p.add_argument('--controlled-growth',action='store_true')
    args,rest=p.parse_known_args()
    if args.tactical_refresh:
        required=('--seed-once','--correctness-plan','--correctness-arm','--bounded',
            '--king-guard','--deadline-contract','--coalesced-kluss','--resolve-throughout','--idle-belief-budget')
        if not all(x in rest for x in required) or rest[rest.index('--correctness-arm')+1:][:1]!=['combined']:
            raise ValueError('Tactical refresh requires the complete combined parent')
        from benchmarks.misty_tactical_refresh.policy import Controller,CombinedController
        from benchmarks.misty_idle_budget import policy
        policy.Controller=CombinedController if args.controlled_growth else Controller
        from benchmarks.misty_seed_once import adapter
    else:
        from benchmarks.misty_issue_combination import adapter
        if args.controlled_growth:rest.insert(0,'--controlled-growth')
    sys.argv=[adapter.__file__,*rest]
    adapter.main()


if __name__=='__main__':main()
