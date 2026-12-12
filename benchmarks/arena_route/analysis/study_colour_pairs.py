#!/usr/bin/env python3
"""One colour's games of a study, arms with a setting against arms without it, paired on shared seeds.

  python study_colour_pairs.py RUN_DIR COLOUR ON_ARM:OFF_ARM [ON_ARM:OFF_ARM ...]

For a setting that only acts with one colour (an opening line), the candidate's games of that colour in each ON
arm are set against the same pair's game in the matching OFF arm (same seeds, same opponent, the setting the only
difference). Printed: each arm's score in that colour, games won and lost by king capture within 16 plies, and the
difference ON minus OFF in points per hundred games, for each comparison and for all together, with a bootstrap
95% interval over pairs (a pair's games in all comparisons are drawn together).
"""
import collections
import json
import random
import sys


def main():
    run, colour = sys.argv[1], sys.argv[2]
    comps = [tuple(x.split(':')) for x in sys.argv[3:]]
    rows = collections.defaultdict(dict)
    for line in open(run + '/rows.jsonl'):
        r = json.loads(line)
        if r['color'] == colour and not r.get('infra'):
            rows[r['arm']][r['pair']] = r
    for arm in sorted({a for c in comps for a in c}):
        v = list(rows[arm].values())
        quick = lambda r: r['plies'] <= 16 and r['reason'] == 'King capturable'
        print(f"  {arm:5s} {colour}: {len(v):3d} games {100 * sum(r['points'] for r in v) / len(v):5.1f}%  "
              f"won at once {sum(quick(r) and r['points'] == 1 for r in v):3d}  lost at once {sum(quick(r) and r['points'] == 0 for r in v):3d}  "
              f"median plies {sorted(r['plies'] for r in v)[len(v) // 2]}")
    rng = random.Random(7)

    def read(pairs_of):
        ids = sorted(pairs_of)
        mean = lambda sample: 100 * sum(sum(pairs_of[p]) for p in sample) / sum(len(pairs_of[p]) for p in sample)
        boots = sorted(mean([rng.choice(ids) for _ in ids]) for _ in range(4000))
        return mean(ids), boots[100], boots[3899], sum(len(v) for v in pairs_of.values())

    everything = collections.defaultdict(list)
    for on, off in comps:
        diffs = collections.defaultdict(list)
        for p in set(rows[on]) & set(rows[off]):
            d = rows[on][p]['points'] - rows[off][p]['points']
            diffs[p].append(d)
            everything[p].append(d)
        m, lo, hi, n = read(diffs)
        print(f'  {on} minus {off}: {m:+5.1f} points [{lo:+5.1f}, {hi:+5.1f}] over {n} paired games')
    if len(comps) > 1:
        m, lo, hi, n = read(everything)
        print(f'  all together: {m:+5.1f} points [{lo:+5.1f}, {hi:+5.1f}] over {n} paired games')


if __name__ == '__main__':
    main()
