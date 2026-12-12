"""Regression for downstream option ownership in the experiment's CLI wrapper."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_seed_once.adapter import parse_options


def run():
    rows = []
    for enabled in (False, True):
        for arm in ('seed', 'combined'):
            for seed_form in (['--seed', '2400001'], ['--seed=2400001']):
                parent = ['--bounded', '--idle-belief-budget', *seed_form,
                          '--stockfish', '/tmp/engine', '--metrics', '/tmp/metrics']
                own = (['--seed-once', '--correctness-plan', '/tmp/plan.json',
                        '--correctness-arm', arm] if enabled else [])
                options, rest = parse_options(own + parent)
                assert options.seed_once is enabled and rest == parent
                assert options.correctness_arm == (arm if enabled else None)
                rows.append(dict(enabled=enabled, arm=arm, seedForm=seed_form, preserved=True))
    # Unknown prefixes must stay with the downstream parser, too.
    options, rest = parse_options(['--seed-on', '--correctness-p', 'x'])
    assert not options.seed_once and options.correctness_plan is None
    assert rest == ['--seed-on', '--correctness-p', 'x']
    # Reproduce the exact old bug without launching or replaying a failed game.
    old = argparse.ArgumentParser(add_help=False)
    old.add_argument('--seed-once', action='store_true')
    options, rest = old.parse_known_args(['--seed', '2400001'])
    assert options.seed_once and rest == ['2400001']
    return dict(passed=True, cases=rows, oldPrefixConsumptionReproduced=True,
                unknownPrefixesPreserved=True, strengthEvidence=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with args.output.open('x') as stream:
        json.dump(run(), stream, indent=2)
        stream.write('\n')
