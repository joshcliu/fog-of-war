"""Explicit controlled-growth arm on the unchanged combined release route."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument('--controlled-growth', action='store_true')
    args, rest = p.parse_known_args()
    if args.controlled_growth:
        required = ('--seed-once', '--correctness-plan', '--correctness-arm',
                    '--bounded', '--king-guard', '--deadline-contract',
                    '--coalesced-kluss', '--resolve-throughout', '--idle-belief-budget')
        if not all(flag in rest for flag in required):
            raise ValueError('Controlled growth requires the complete combined parent')
        if rest[rest.index('--correctness-arm')+1:][:1] != ['combined']:
            raise ValueError('Controlled growth requires combined correctness')
        from benchmarks.misty_issue_combination.policy import Controller
        from benchmarks.misty_idle_budget import policy
        policy.Controller = Controller
    from benchmarks.misty_seed_once import adapter
    sys.argv = [adapter.__file__, *rest]
    adapter.main()


if __name__ == '__main__':
    main()
