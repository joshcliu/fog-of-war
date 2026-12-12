#!/usr/bin/env python3
"""The shelter metric and search speed by arm and ply band, from a run's candidate metrics.

  python shelter_metric.py RUN [RUN ...]

shelterUnits (worker fast87): the open-line units at our king on the first board of the belief when we move.
Speed: expansions per second of the search loop on searched moves. Reads saved files only.
"""
import collections
import json
import os
import sys

BANDS = [(1, 20), (21, 40), (41, 60), (61, 80), (81, 120), (121, 10**6)]


def main():
    units = collections.defaultdict(lambda: collections.defaultdict(list))
    speed = collections.defaultdict(list)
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
                if 'shelterUnits' not in r or 'seq' not in r:
                    continue
                ply = 2 * int(r['seq']) - (1 if white else 0)
                band = next(i for i, (lo, hi) in enumerate(BANDS) if lo <= ply <= hi)
                units[arm][band].append(r['shelterUnits'])
                units[arm]['all'].append(r['shelterUnits'])
                if r.get('loopSeconds', 0) > 0.2:
                    speed[arm].append(r.get('loopExpansions', 0) / r['loopSeconds'])
    head = ' | '.join(f"{lo}-{hi if hi < 10**6 else ''}".ljust(13) for lo, hi in BANDS)
    print(f"  {'arm':6s} games | mean units (share of moves with none) by ply: {head} | all           | expansions/s (median)")
    for arm in sorted(units):
        parts = []
        for key in list(range(len(BANDS))) + ['all']:
            v = units[arm].get(key, [])
            parts.append(f"{sum(v) / len(v):4.2f} ({100 * sum(x == 0 for x in v) / len(v):3.0f}%)".ljust(13) if v else ' ' * 13)
        sp = sorted(speed[arm])
        print(f"  {arm:6s} {games[arm]:5d} | {' | '.join(parts)} | {sp[len(sp) // 2]:6.0f}" if sp else f"  {arm:6s} {games[arm]:5d} | {' | '.join(parts)}")


if __name__ == '__main__':
    main()
