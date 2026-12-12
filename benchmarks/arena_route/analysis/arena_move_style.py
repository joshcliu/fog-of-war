#!/usr/bin/env python3
"""Per team, from saved arena replays: what its moves do to what the opponent can see of it.

  python3 arena_move_style.py FOLDER [FOLDER ...] [--from-ply N] [--to-ply N] [--min-sides N]

For every move of a team (frames give the true board and both views before and after):
  shown +      change in the number of the mover's men in the opponent's view (after the move minus before)
  lands seen   the square moved to is in the opponent's view after the move
  capture      the move took a man
Means per game side, then over the team's game sides, with standard errors. Captures change what is seen for
their own reasons, so the first two are also given for moves that take nothing.
"""
import collections
import glob
import json
import math
import os
import sys

FILES = 'abcdefgh'


def square(name):
    return FILES.index(name[0]) + 8 * (int(name[1]) - 1)


def shown(board, view, white_owner):
    return sum(1 for i, c in enumerate(board) if c != '-' and c.isupper() == white_owner and view[i] != '?')


def mean_se(values):
    n = len(values)
    if not n:
        return float('nan'), float('nan')
    m = sum(values) / n
    se = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1) / n) if n > 1 else float('nan')
    return m, se


def main():
    args = sys.argv[1:]
    low, high, min_sides = 0, 10 ** 6, 15
    for flag in ('--from-ply', '--to-ply', '--min-sides'):
        if flag in args:
            i = args.index(flag)
            value = int(args[i + 1])
            del args[i:i + 2]
            if flag == '--from-ply':
                low = value
            elif flag == '--to-ply':
                high = value
            else:
                min_sides = value
    done = set()
    per_team = collections.defaultdict(lambda: collections.defaultdict(list))
    for folder in args:
        for path in sorted(glob.glob(os.path.join(folder, '*.json'))):
            try:
                game = json.load(open(path))
            except (ValueError, OSError):
                continue
            if not isinstance(game, dict) or 'frames' not in game or game.get('id') in done:
                continue
            frames = game['frames']
            if isinstance(frames, str):
                frames = json.loads(frames)
            if len(frames) < 20:
                continue
            done.add(game['id'])
            sums = {True: collections.Counter(), False: collections.Counter()}
            for i in range(1, len(frames)):
                if not low <= i < high:
                    continue
                white = i % 2 == 1                       # the mover of ply i
                move = frames[i].get('move')
                other = 'black' if white else 'white'
                before, after = frames[i - 1], frames[i]
                if not move or len(before.get(other) or '') != 64 or len(after.get(other) or '') != 64:
                    continue
                to = square(move[2:4])
                capture = before['board'][to] != '-'
                delta = shown(after['board'], after[other], white) - shown(before['board'], before[other], white)
                seen = after[other][to] != '?'
                s = sums[white]
                s['moves'] += 1
                s['shown'] += delta
                s['seen'] += seen
                s['capture'] += capture
                if not capture:
                    s['quiet'] += 1
                    s['quiet shown'] += delta
                    s['quiet seen'] += seen
            for white in (True, False):
                s = sums[white]
                if s['moves'] < 5 or s['quiet'] < 5:
                    continue
                t = per_team[game['white' if white else 'black']]
                t['shown'].append(s['shown'] / s['moves'])
                t['seen'].append(s['seen'] / s['moves'])
                t['capture'].append(s['capture'] / s['moves'])
                t['quiet shown'].append(s['quiet shown'] / s['quiet'])
                t['quiet seen'].append(s['quiet seen'] / s['quiet'])
    print(f"{len(done)} games, plies {low} to {high if high < 10 ** 6 else 'the end'}")
    print(f"{'team':<22}{'sides':>6}  {'shown + (se)':>16}  {'lands seen (se)':>18}  {'capture':>8}  {'quiet: shown +':>16}  {'quiet: lands seen':>18}")
    for team in sorted(per_team, key=lambda t: mean_se(per_team[t]['quiet shown'])[0]):
        t = per_team[team]
        if len(t['shown']) < min_sides:
            continue
        a, b, c, d, e = (mean_se(t[k]) for k in ('shown', 'seen', 'capture', 'quiet shown', 'quiet seen'))
        print(f"{team[:21]:<22}{len(t['shown']):>6}  {a[0]:+8.3f} ({a[1]:.3f})  {100 * b[0]:9.1f}% ({100 * b[1]:.1f})  {100 * c[0]:7.1f}%  "
              f"{d[0]:+8.3f} ({d[1]:.3f})  {100 * e[0]:9.1f}% ({100 * e[1]:.1f})")


if __name__ == '__main__':
    main()
