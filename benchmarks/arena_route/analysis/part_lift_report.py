#!/usr/bin/env python3
"""The part what-if's worker log: what the belief knew of each part of the opponent's position, and how often a lift acted.

  python part_lift_report.py RUN_DIR

Reads the candidate's metric rows of every finished game (RUN_DIR/metrics/ARM-PAIR-COLOUR.candidate.jsonl; worker
fast71 writes truthKingShare, truthQueenShare, truthPiecesShare, truthPawnsShare and truthThreatShare at every
search that has the runner's truth file, and truthPartLifted, truthKingLifted or truthLifted when a lift acted).
A share is the belief's weight on boards that agree with the truth on that part: the opponent king's square; its
queens' squares; its knights, bishops, rooks and queens; its pawns; the set of its men that attack our king's
square or a square next to it.

Per arm and stage of the game (our move number): searches, the share of them with a weighted belief (the others
have nothing to lift), then for each part the mean share and the share of searches in which the belief gives the
truth under a tenth, and the share of searches in which the arm's lift acted. The control arm's rows are what our
belief knows today against this opponent.
"""
import collections
import json
import os
import sys

BANDS = [(1, 11), (11, 21), (21, 31), (31, 41), (41, 10**6)]
PARTS = [('king', 'truthKingShare'), ('queen', 'truthQueenShare'), ('pieces', 'truthPiecesShare'),
         ('pawns', 'truthPawnsShare'), ('threat', 'truthThreatShare')]
LIFTS = ('truthPartLifted', 'truthKingLifted', 'truthLifted')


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
            row = tuple(m.get(key) for _, key in PARTS) + (any(bool(m.get(k)) for k in LIFTS),)
            for key in [next(f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+' for lo, hi in BANDS if lo <= i < hi), 'all']:
                stats[arm][key].append(row)
    print(f'{run}: {len(done)} games')
    print('  arm   our moves  searches | known | ' + ' | '.join(f'{name}: mean, under 10%' for name, _ in PARTS) + ' | lift acted')
    for arm in sorted(stats):
        for key in [f'{lo}-{hi - 1}' if hi < 10**6 else f'{lo}+' for lo, hi in BANDS] + ['all']:
            rows = stats[arm].get(key, [])
            if not rows:
                continue
            cells, known = [], 0
            for p in range(len(PARTS)):
                values = [r[p] for r in rows if r[p] is not None and r[p] >= 0]
                known = max(known, len(values))
                if values:
                    cells.append(f'{100 * sum(values) / len(values):5.1f}% {100 * sum(v < .1 for v in values) / len(values):5.1f}%')
                else:
                    cells.append('     -      -')
            print(f"  {arm:5s} {key:9s} {len(rows):8d} | {100 * known / len(rows):5.1f}% | " + ' | '.join(cells)
                  + f" | {100 * sum(r[-1] for r in rows) / len(rows):5.1f}%")


if __name__ == '__main__':
    main()
