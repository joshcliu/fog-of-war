"""Independent opt-in repair arms on the frozen idle-budget controller."""
import argparse
from functools import partial
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--private-emergency', action='store_true')
    parser.add_argument('--evidence-guard', action='store_true')
    parser.add_argument('--shadow-belief', action='store_true')
    args, rest = parser.parse_known_args()
    parent_path = ROOT/'benchmarks/misty_idle_budget/adapter.py'
    if not any(vars(args).values()):
        os.execv(sys.executable, [sys.executable, str(parent_path), *rest])
    required = ('--idle-belief-budget', '--resolve-throughout', '--bounded',
                '--king-guard', '--deadline-contract', '--coalesced-kluss')
    if not all(flag in rest for flag in required):
        raise ValueError('Resilience arms require the frozen idle-budget flags')
    from benchmarks.misty_resilience.controller import Controller
    from benchmarks.misty_deadline_contract import adapter as base
    from benchmarks.misty_resolve_throughout import adapter as parent
    base.Controller = partial(Controller, private_emergency=args.private_emergency,
        evidence_guard=args.evidence_guard, shadow_belief=args.shadow_belief)
    sys.argv = [str(Path(parent.__file__)), *[v for v in rest if v != '--idle-belief-budget']]
    parent.main()


if __name__ == '__main__':
    main()
