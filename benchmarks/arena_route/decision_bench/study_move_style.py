#!/usr/bin/env python3
"""Per arm of a game study: what the candidate's moves do to what the opponent can see of it (see
analysis/arena_move_style.py for the same on arena replays).

  python3 study_move_style.py RUN [RUN ...] [--from-ply N] [--arms A,B]

Game files RUN/games/ARM-NNN-COLOR.json.gz (COLOR = the candidate's colour). Per candidate move from ply N
(default 16): change in own men in the opponent's view, whether the square moved to is in the opponent's view
after the move, capture; and the same for moves that take nothing. Means over game sides with standard errors.
Also the share of the opponent's men the candidate sees and of its own men the opponent sees, plies 20 to 79.
"""
import collections
import glob
import gzip
import json
import math
import sys

FILES = 'abcdefgh'


def square(name):
    return FILES.index(name[0]) + 8 * (int(name[1]) - 1)


def shown(board, view, white_owner):
    return sum(1 for i, c in enumerate(board) if c != '-' and c.isupper() == white_owner and view[i] != '?')


def men(board, white_owner):
    return sum(1 for c in board if c != '-' and c.isupper() == white_owner)


def mean_se(values):
    n = len(values)
    if not n:
        return float('nan'), float('nan')
    m = sum(values) / n
    return m, (math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1) / n) if n > 1 else float('nan'))


def main():
    args = sys.argv[1:]
    low, arms = 16, None
    if '--from-ply' in args:
        i = args.index('--from-ply')
        low = int(args[i + 1])
        del args[i:i + 2]
    if '--arms' in args:
        i = args.index('--arms')
        arms = set(args[i + 1].split(','))
        del args[i:i + 2]
    per_arm = collections.defaultdict(lambda: collections.defaultdict(list))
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
            other = 'black' if white else 'white'
            own = 'white' if white else 'black'
            s = collections.Counter()
            for i in range(1, len(frames)):
                before, after = frames[i - 1], frames[i]
                if 20 <= i < 80:
                    s['sees'] += shown(after['board'], after[own], not white)
                    s['their men'] += men(after['board'], not white)
                    s['is seen'] += shown(after['board'], after[other], white)
                    s['own men'] += men(after['board'], white)
                if i < low or (i % 2 == 1) != white or not after.get('move'):
                    continue
                to = square(after['move'][2:4])
                capture = before['board'][to] != '-'
                delta = shown(after['board'], after[other], white) - shown(before['board'], before[other], white)
                seen = after[other][to] != '?'
                s['moves'] += 1
                s['shown'] += delta
                s['seen'] += seen
                s['capture'] += capture
                if not capture:
                    s['quiet'] += 1
                    s['quiet shown'] += delta
                    s['quiet seen'] += seen
            if s['moves'] < 5 or s['quiet'] < 5:
                continue
            t = per_arm[arm]
            t['shown'].append(s['shown'] / s['moves'])
            t['seen'].append(s['seen'] / s['moves'])
            t['capture'].append(s['capture'] / s['moves'])
            t['quiet shown'].append(s['quiet shown'] / s['quiet'])
            t['quiet seen'].append(s['quiet seen'] / s['quiet'])
            if s['their men'] and s['own men']:
                t['sees'].append(s['sees'] / s['their men'])
                t['is seen'].append(s['is seen'] / s['own men'])
    print(f"{', '.join(args)}: candidate moves from ply {low}")
    print(f"{'arm':<7}{'sides':>6}  {'shown + (se)':>16}  {'lands seen (se)':>17}  {'capture':>8}  {'quiet: shown +':>16}  {'quiet: lands seen':>18}  {'sees 20-79':>12}  {'is seen 20-79':>14}")
    for arm in sorted(per_arm):
        t = per_arm[arm]
        a, b, c, d, e, f, g = (mean_se(t[k]) for k in ('shown', 'seen', 'capture', 'quiet shown', 'quiet seen', 'sees', 'is seen'))
        print(f"{arm:<7}{len(t['shown']):>6}  {a[0]:+8.3f} ({a[1]:.3f})  {100 * b[0]:8.1f}% ({100 * b[1]:.1f})  {100 * c[0]:7.1f}%  "
              f"{d[0]:+8.3f} ({d[1]:.3f})  {100 * e[0]:9.1f}% ({100 * e[1]:.1f})  {100 * f[0]:6.1f}% ({100 * f[1]:.1f})  {100 * g[0]:7.1f}% ({100 * g[1]:.1f})")


if __name__ == '__main__':
    main()
