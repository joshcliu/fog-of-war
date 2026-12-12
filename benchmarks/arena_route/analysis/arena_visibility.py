#!/usr/bin/env python3
"""Who sees whose men, team by team, from saved arena replays (true boards and both sides' views).

  python3 arena_visibility.py FOLDER [FOLDER ...] [--level] [--min-sides N] [--pair "TEAM A" "TEAM B"]

Every FOLDER holds replay files (ID.json, as the arena serves them: frames with `board`, `white`, `black`);
a game found in several folders is read once. For every frame and each side: how many of the other side's
men stand on squares that side can see. Per team, by ply band, over all its game sides:

  sees      the share of the opponent's men in the team's view
  is seen   the share of the team's own men in the opponent's view

`--level` keeps only frames where the two sides' material differs by at most one point, so that the numbers
are not simply those of the side that is ahead. The last columns give, for plies 20 to 79, the mean over game
sides of (sees - is seen) with its standard error: a team's balance of sight.
"""
import collections
import glob
import json
import math
import os
import sys

BANDS = ((0, 20, '0-19'), (20, 40, '20-39'), (40, 60, '40-59'), (60, 80, '60-79'), (80, 10 ** 6, '80+'))
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def band(ply):
    for low, high, name in BANDS:
        if low <= ply < high:
            return name


def main():
    args = sys.argv[1:]
    level = '--level' in args
    if level:
        args.remove('--level')
    min_sides = 15
    if '--min-sides' in args:
        i = args.index('--min-sides')
        min_sides = int(args[i + 1])
        del args[i:i + 2]
    pair = None
    if '--pair' in args:
        i = args.index('--pair')
        pair = (args[i + 1], args[i + 2])
        del args[i:i + 3]
    seen_games = set()
    # stats[team][band] = [seen by team, opponent's men, team's men seen by opponent, team's men]
    stats = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, 0]))
    sides = collections.Counter()
    balance = collections.defaultdict(list)
    for folder in args:
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            try:
                game = json.load(open(path))
            except (ValueError, OSError):
                continue
            if not isinstance(game, dict) or 'frames' not in game or game.get('id') in seen_games:
                continue
            frames = game['frames']
            if isinstance(frames, str):
                frames = json.loads(frames)
            if len(frames) < 20:
                continue
            names = {'white': game['white'], 'black': game['black']}
            if pair and set(names.values()) != set(pair):
                continue
            seen_games.add(game['id'])
            per_side = {'white': [0, 0, 0, 0], 'black': [0, 0, 0, 0]}
            for index, frame in enumerate(frames):
                board = frame['board']
                ply = frame.get('ply', index)
                if level:
                    white = sum(VALUE[c.lower()] for c in board if c.isupper())
                    black = sum(VALUE[c] for c in board if c.islower())
                    if abs(white - black) > 1:
                        continue
                name = band(ply)
                for side, other in (('white', 'black'), ('black', 'white')):
                    view = frame.get(side)
                    if not view or len(view) != 64:
                        continue
                    theirs = [i for i, c in enumerate(board) if c != '-' and (c.islower() if side == 'white' else c.isupper())]
                    shown = sum(1 for i in theirs if view[i] != '?')
                    a = stats[names[side]][name]
                    a[0] += shown
                    a[1] += len(theirs)
                    b = stats[names[other]][name]
                    b[2] += shown
                    b[3] += len(theirs)
                    if 20 <= ply < 80:
                        per_side[side][0] += shown
                        per_side[side][1] += len(theirs)
                        per_side[other][2] += shown
                        per_side[other][3] += len(theirs)
            for side in ('white', 'black'):
                sides[names[side]] += 1
                p = per_side[side]
                if p[1] and p[3]:
                    balance[names[side]].append(p[0] / p[1] - p[2] / p[3])
    print(f"{len(seen_games)} games{' (level material only)' if level else ''}{' between ' + ' and '.join(pair) if pair else ''}")
    header = f"{'team':<22}{'sides':>6}  " + '  '.join(f"{name:>13}" for _, _, name in BANDS) + '   balance 20-79 (se)'
    print(header)
    print(f"{'':<22}{'':>6}  " + '  '.join(f"{'sees / seen':>13}" for _ in BANDS))
    order = sorted(stats, key=lambda t: -(sum(balance[t]) / len(balance[t]) if balance[t] else -9))
    for team in order:
        if sides[team] < min_sides:
            continue
        cells = []
        for _, _, name in BANDS:
            a = stats[team][name]
            if a[1] and a[3]:
                cells.append(f"{100 * a[0] / a[1]:5.1f} /{100 * a[2] / a[3]:5.1f}")
            else:
                cells.append(f"{'':>12}")
        values = balance[team]
        mean = sum(values) / len(values) if values else float('nan')
        se = math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1) / len(values)) if len(values) > 1 else float('nan')
        print(f"{team[:21]:<22}{sides[team]:>6}  " + '  '.join(f"{c:>13}" for c in cells) + f"   {100 * mean:+5.1f} ({100 * se:.1f})")


if __name__ == '__main__':
    main()
