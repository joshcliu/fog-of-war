#!/usr/bin/env python3
"""Does the side that sees more of the other, at level material, go on to win? From saved arena replays.

  python3 sight_outcome.py FOLDER [FOLDER ...] [--from P] [--to Q] [--min-frames N]

Per decided or drawn game: x = White's balance of sight (share of Black's men White sees minus share of
White's men Black sees) over the frames of plies P to Q-1 (default 20 to 39) where material differs by at
most a point; y = White's points. Printed:

  - White's mean points by third of x (no adjustment);
  - the slope of y on x, in points of score per 10 points of balance, first plain, then with one strength
    term per team (y = c + b x + s[white] - s[black], least squares), so that a strong team that also sees
    more does not make the slope; 95% interval from 2,000 bootstrap draws of games;
  - the same slope inside the games of each team with 40 or more games (the team's own balance against its
    own points, no opponent adjustment).

An association, not an effect: seeing more at level material can itself be the sign of a better position.
"""
import collections
import glob
import json
import os
import random
import sys

import numpy as np

VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
POINTS = {'1-0': 1.0, '0-1': 0.0, '1/2-1/2': 0.5}


def option(args, name, default):
    if name in args:
        i = args.index(name)
        value = int(args[i + 1])
        del args[i:i + 2]
        return value
    return default


def slope(rows, teams, adjust):
    x = np.array([r[0] for r in rows])
    y = np.array([r[1] for r in rows])
    cols = [np.ones(len(rows)), x]
    if adjust:
        index = {t: k for k, t in enumerate(teams)}
        design = np.zeros((len(rows), len(teams)))
        for k, r in enumerate(rows):
            design[k, index[r[2]]] += 1
            design[k, index[r[3]]] -= 1
        cols += [design[:, k] for k in range(len(teams))]
    a = np.column_stack(cols)
    coef = np.linalg.lstsq(a, y, rcond=None)[0]
    return coef[1]


def with_interval(rows, teams, adjust, draws=2000):
    rng = random.Random(20261208)
    point = slope(rows, teams, adjust)
    boots = sorted(slope([rng.choice(rows) for _ in rows], teams, adjust) for _ in range(draws))
    return point, boots[int(0.025 * draws)], boots[int(0.975 * draws) - 1]


def main():
    args = sys.argv[1:]
    first = option(args, '--from', 20)
    last = option(args, '--to', 40)
    min_frames = option(args, '--min-frames', 8)
    seen = set()
    rows = []
    for folder in args:
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            try:
                game = json.load(open(path))
            except (ValueError, OSError):
                continue
            if not isinstance(game, dict) or 'frames' not in game or game.get('id') in seen:
                continue
            if game.get('result') not in POINTS:
                continue
            frames = game['frames']
            if isinstance(frames, str):
                frames = json.loads(frames)
            seen.add(game['id'])
            p = [0, 0, 0, 0]
            used = 0
            for index, frame in enumerate(frames):
                ply = frame.get('ply', index)
                if not first <= ply < last:
                    continue
                board = frame['board']
                white = sum(VALUE[c.lower()] for c in board if c.isupper())
                black = sum(VALUE[c] for c in board if c.islower())
                if abs(white - black) > 1:
                    continue
                wv, bv = frame.get('white'), frame.get('black')
                if not wv or not bv or len(wv) != 64 or len(bv) != 64:
                    continue
                blacks = [i for i, c in enumerate(board) if c != '-' and c.islower()]
                whites = [i for i, c in enumerate(board) if c != '-' and c.isupper()]
                p[0] += sum(1 for i in blacks if wv[i] != '?')
                p[1] += len(blacks)
                p[2] += sum(1 for i in whites if bv[i] != '?')
                p[3] += len(whites)
                used += 1
            if used < min_frames or not p[1] or not p[3]:
                continue
            rows.append((p[0] / p[1] - p[2] / p[3], POINTS[game['result']], game['white'], game['black']))
    teams = sorted({r[2] for r in rows} | {r[3] for r in rows})
    print(f'{len(rows)} games with {min_frames}+ level-material frames in plies {first}-{last - 1}; {len(teams)} teams')
    order = sorted(rows)
    third = len(order) // 3
    for name, part in (('lowest third', order[:third]), ('middle third', order[third:2 * third]), ('highest third', order[2 * third:])):
        xs = [r[0] for r in part]
        print(f"  White's balance {name:<14} mean {100 * sum(xs) / len(xs):+6.1f}: White scores {100 * sum(r[1] for r in part) / len(part):5.1f}% of {len(part)}")
    for label, adjust in (('plain', False), ('with a strength term per team', True)):
        b, low, high = with_interval(rows, teams, adjust)
        print(f'  slope {label}: {10 * b:+.1f} points of score per 10 points of balance [{10 * low:+.1f}, {10 * high:+.1f}]')
    count = collections.Counter()
    for r in rows:
        count[r[2]] += 1
        count[r[3]] += 1
    print('  inside one team (its balance against its points):')
    for team, n in count.most_common():
        if n < 40:
            continue
        own = [(r[0], r[1], r[2], r[3]) if r[2] == team else (-r[0], 1 - r[1], r[3], r[2]) for r in rows if team in (r[2], r[3])]
        b, low, high = with_interval(own, teams, False, draws=1000)
        mean = sum(r[1] for r in own) / len(own)
        print(f'    {team[:21]:<22}{n:>5} games, scores {100 * mean:5.1f}%, slope {10 * b:+5.1f} [{10 * low:+.1f}, {10 * high:+.1f}]')


if __name__ == '__main__':
    main()
