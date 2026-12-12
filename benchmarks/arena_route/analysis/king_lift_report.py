#!/usr/bin/env python3
"""The king what-if's worker log: what the belief knew of the opponent king, and how often the lift acted.

  python king_lift_report.py RUN_DIR

Reads the candidate's metric rows of every finished game (RUN_DIR/metrics/ARM-PAIR-COLOUR.candidate.jsonl; worker
fast70 writes truthKingShare, truthKingBoards and truthKingLifted at every search that has the runner's truth
file). Per arm and stage of the game (our move number): searches, the share of them with a weighted belief of
two or more boards (the others have nothing to lift), the mean and median weight on the king's true square
before any lift, the share of searches with that weight under a tenth and over nine tenths, and the share of
searches in which the lift acted. The control arm's row is what our belief knows today against this opponent.
"""
import collections
import json
import os
import sys

BANDS = [(1, 11), (11, 21), (21, 31), (31, 41), (41, 10**6)]


def main():
    run = sys.argv[1]
    done = set()
    for line in open(run + '/rows.jsonl'):
        r = json.loads(line)
        if not r.get('infra'):
            done.add((r['arm'], r['pair'], r['color']))
    stats = collections.defaultdict(lambda: collections.defaultdict(list))
    for arm, pair, colour in sorted(done):
        path = f'{run}/metrics/{arm}-{pair:03d}-{colour}.candidate.jsonl'
        if not os.path.exists(path):
            continue
        for i, line in enumerate(open(path), 1):
            m = json.loads(line)
            for key in [next(f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+' for lo, hi in BANDS if lo <= i < hi), 'all']:
                stats[arm][key].append((m.get('truthKingShare'), bool(m.get('truthKingLifted'))))
    print(f'{run}: {len(done)} games')
    print('  arm   our moves  searches | weighted | weight on the true square: mean, median, under 10%, over 90% | lift acted')
    for arm in sorted(stats):
        for key in [f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+' for lo, hi in BANDS] + ['all']:
            rows = stats[arm].get(key, [])
            if not rows:
                continue
            known = sorted(s for s, _ in rows if s is not None and s >= 0)
            n = len(known)
            if not n:
                continue
            print(f"  {arm:5s} {key:9s} {len(rows):8d} | {100 * n / len(rows):5.1f}% | {100 * sum(known) / n:5.1f}% {100 * known[n // 2]:5.1f}% "
                  f"{100 * sum(s < .1 for s in known) / n:5.1f}% {100 * sum(s > .9 for s in known) / n:5.1f}% | "
                  f"{100 * sum(l for _, l in rows) / len(rows):5.1f}%")


if __name__ == '__main__':
    main()
