#!/usr/bin/env python3
"""The king-step floor in a run's candidate metrics: how often the rule replaced the searched move, by arm and band.

  python king_step_metric.py RUN [RUN ...]

Per arm: searched moves with the metric, mean floor of the searched move (kingStep), share where it is 1% or
more, moves replaced by the king check (kingOverride) and by the step rule alone (kingStepRule), by ply band.
"""
import collections
import json
import os
import sys

BANDS = [(1, 40), (41, 80), (81, 120), (121, 10**6)]


def main():
    c = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    games = collections.Counter()
    for run in sys.argv[1:]:
        d = os.path.join(run, 'metrics')
        for f in sorted(os.listdir(d)):
            if not f.endswith('.candidate.jsonl'):
                continue
            arm, _, colour = f[:-len('.candidate.jsonl')].rsplit('-', 2)
            games[arm] += 1
            white = colour == 'white'
            for line in open(os.path.join(d, f)):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if 'kingRiskUsed' not in r or 'seq' not in r:
                    continue
                ply = 2 * int(r['seq']) - (1 if white else 0)
                band = next(i for i, (lo, hi) in enumerate(BANDS) if lo <= ply <= hi)
                for key in (band, 'all'):
                    x = c[arm][key]
                    x['n'] += 1
                    x['override'] += bool(r.get('kingOverride'))
                    x['rule'] += bool(r.get('kingStepRule'))
                    x['floor'] += r.get('kingStep', 0.)
                    x['floor1'] += r.get('kingStep', 0.) >= .01
    print(f"  {'arm':5s} games | by ply band " + ' | '.join(f"{lo}-{hi if hi < 10**6 else ''}" for lo, hi in BANDS) + " | all: moves, king-check replacements per 100, by the step rule per 100, mean floor of the searched move, share with floor 1%+")
    for arm in sorted(c):
        parts = []
        for key in list(range(len(BANDS))) + ['all']:
            x = c[arm][key]
            n = max(1, x['n'])
            parts.append(f"{x['n']:5d} {100 * x['override'] / n:4.1f} {100 * x['rule'] / n:4.1f} {100 * x['floor'] / n:4.2f}% {100 * x['floor1'] / n:3.0f}%")
        print(f"  {arm:5s} {games[arm]:4d} | " + ' | '.join(parts))


if __name__ == '__main__':
    main()
