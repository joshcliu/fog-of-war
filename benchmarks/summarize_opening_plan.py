"""Matched-color opening ablations. Require complete batches before reporting."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random

ROOT = Path(__file__).resolve().parents[1]


def summarize(path):
    plan = json.loads(path.read_text())
    rows = defaultdict(list)
    for job in plan['jobs']:
        batch = json.loads((ROOT / job['output'] / 'summary.json').read_text())
        if len(batch['games']) != job['games']:
            raise ValueError('Incomplete batch: ' + job['name'])
        rows[job['variant']].extend(batch['games'])
    stats = {}
    for variant, games in rows.items():
        scores = [g['score'] for g in games]
        stats[variant] = {'games': len(games), 'wins': scores.count(1.), 'draws': scores.count(.5),
                          'losses': scores.count(0.), 'points': sum(scores),
                          'failures': sum(g['failure'] is not None for g in games),
                          'scores': {str(g['seed']): g['score'] for g in games},
                          'openingMoves': {str(g['seed']): g['metrics'][0]['move'] for g in games}}
    comparisons = {}
    for variant, control in [('d4', 'white-control'), ('black-mix', 'black-control')]:
        if variant not in stats:
            continue
        a, b = stats[variant]['scores'], stats[control]['scores']
        if a.keys() != b.keys():
            raise ValueError('Mismatched seeds')
        deltas = [a[s] - b[s] for s in a]
        rng = random.Random(743)
        means = sorted(sum(rng.choices(deltas, k=len(deltas))) / len(deltas) for _ in range(10000))
        comparisons[variant] = {'matchedSeeds': len(deltas), 'pointGain': sum(deltas),
                                'meanScoreGain': sum(deltas) / len(deltas),
                                'matchedBootstrap95': [means[249], means[9749]],
                                'deltas': dict(zip(a, deltas))}
    result = {'plan': plan, 'variants': stats, 'comparisons': comparisons,
              'limits': 'Small matched-color experiment against our incumbent, not the arena leaders. '
                        'Interval resamples seed-matched differences; it is not an arena Elo estimate.'}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.plan)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('variants', 'comparisons')}, indent=2))
