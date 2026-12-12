#!/usr/bin/env python3
"""Per arm of a game study: the balance of sight, as analysis/arena_visibility.py gives it per arena team.

  python3 study_sight.py RUN [RUN ...] [--level] [--arms A,B]

Per candidate game side and ply band: the share of the opponent's men in the candidate's view (sees) and the
share of the candidate's men in the opponent's view (is seen); the balance (sees minus is seen) over plies 20
to 79 per game side, with its standard error. --level keeps frames where material differs by at most a point.
"""
import collections
import glob
import gzip
import json
import math
import sys

BANDS = ((0, 20, '0-19'), (20, 40, '20-39'), (40, 60, '40-59'), (60, 80, '60-79'), (80, 10 ** 6, '80+'))
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def main():
    args = sys.argv[1:]
    level = '--level' in args
    if level:
        args.remove('--level')
    arms = None
    if '--arms' in args:
        i = args.index('--arms')
        arms = set(args[i + 1].split(','))
        del args[i:i + 2]
    stats = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, 0]))
    balance = collections.defaultdict(list)
    sides = collections.Counter()
    for run in args:
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.split('/')[-1]
            arm = name.split('-')[0]
            if arms and arm not in arms:
                continue
            white = '-white.' in name
            try:
                frames = json.load(gzip.open(path, 'rt'))['frames']
            except (ValueError, OSError, KeyError):
                continue
            if len(frames) < 20:
                continue
            own, other = ('white', 'black') if white else ('black', 'white')
            p = [0, 0, 0, 0]
            for i, frame in enumerate(frames):
                board = frame['board']
                if level:
                    w = sum(VALUE[c.lower()] for c in board if c.isupper())
                    b = sum(VALUE[c] for c in board if c.islower())
                    if abs(w - b) > 1:
                        continue
                theirs = [k for k, c in enumerate(board) if c != '-' and c.isupper() != white]
                mine = [k for k, c in enumerate(board) if c != '-' and c.isupper() == white]
                sees = sum(1 for k in theirs if frame[own][k] != '?')
                seen = sum(1 for k in mine if frame[other][k] != '?')
                for low, high, band in BANDS:
                    if low <= i < high:
                        a = stats[arm][band]
                        a[0] += sees
                        a[1] += len(theirs)
                        a[2] += seen
                        a[3] += len(mine)
                if 20 <= i < 80:
                    p[0] += sees
                    p[1] += len(theirs)
                    p[2] += seen
                    p[3] += len(mine)
            sides[arm] += 1
            if p[1] and p[3]:
                balance[arm].append(p[0] / p[1] - p[2] / p[3])
    print(f"{', '.join(args)}{' (level material only)' if level else ''}")
    print(f"{'arm':<7}{'sides':>6}  " + '  '.join(f"{band:>13}" for _, _, band in BANDS) + '   balance 20-79 (se)')
    print(f"{'':<7}{'':>6}  " + '  '.join(f"{'sees / seen':>13}" for _ in BANDS))
    for arm in sorted(stats):
        cells = []
        for _, _, band in BANDS:
            a = stats[arm][band]
            cells.append(f"{100 * a[0] / a[1]:5.1f} /{100 * a[2] / a[3]:5.1f}" if a[1] and a[3] else '')
        v = balance[arm]
        m = sum(v) / len(v)
        se = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1) / len(v))
        print(f"{arm:<7}{sides[arm]:>6}  " + '  '.join(f"{c:>13}" for c in cells) + f"   {100 * m:+5.1f} ({100 * se:.1f})")


if __name__ == '__main__':
    main()
