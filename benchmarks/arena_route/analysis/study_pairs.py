#!/usr/bin/env python3
"""Each arm of a study minus a control arm on shared seed pairs, with a paired bootstrap interval.

  python study_pairs.py CONTROL RUN [RUN...]

A unit is a seed pair (both colours). Only pairs in which both arms have finished both games are used. A game
played twice counts once, the first to finish (as study_score.py). Rows of several runs are read together, so a
study spread over two run folders with the same arm names is one study here.
"""
import collections
import json
import os
import random
import sys


def main():
    control = sys.argv[1]
    pairs = collections.defaultdict(lambda: collections.defaultdict(dict))
    for run in sys.argv[2:]:
        if not os.path.exists(f'{run}/rows.jsonl'):
            continue
        for line in open(f'{run}/rows.jsonl'):
            r = json.loads(line)
            pairs[r['arm']][r['pair']].setdefault(r['color'], r['points'])
    full = {arm: {p: sum(c.values()) / 2 for p, c in by.items() if len(c) == 2} for arm, by in pairs.items()}
    if control not in full:
        sys.exit(f'no finished pair of {control}')
    print(f'minus {control} on shared seed pairs (points, 95% paired interval)')
    for arm in sorted(full):
        if arm == control:
            continue
        shared = sorted(set(full[arm]) & set(full[control]))
        if not shared:
            continue
        diffs = [full[arm][p] - full[control][p] for p in shared]
        rng = random.Random(5)
        boots = sorted(sum(diffs[rng.randrange(len(diffs))] for _ in diffs) / len(diffs) for _ in range(4000))
        a = sum(full[arm][p] for p in shared) / len(shared)
        c = sum(full[control][p] for p in shared) / len(shared)
        print(f'  {arm:8s} {len(shared):4d} pairs: {100 * a:5.1f}% against {100 * c:5.1f}%, {100 * (a - c):+5.1f} [{100 * boots[100]:+5.1f}, {100 * boots[3899]:+5.1f}]')


if __name__ == '__main__':
    main()
