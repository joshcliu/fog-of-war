#!/usr/bin/env python3
"""Split each team's errors (arena_accuracy.py's move file) into unforced ones and chances given back.

  python accuracy_split.py ACCURACY.jsonl MIN_LIVE_MOVES [TEAM,TEAM]

A live own move (score before above -0.7) with an error of 0.3 or more is
  a chance given back   when the opponent's move just before it had itself given away 0.3 or more;
  unforced              when the opponent's move before it gave away less than 0.15.
Per team and version, per 100 live own moves: both rates; the unforced rate by the man moved (king, queen, rook,
knight or bishop, pawn; captures apart) and by the score before the move (ahead: over 0.3; level: -0.3 to 0.3;
behind: under -0.3); the mean error of unforced-position moves (opponent's last error under 0.15) in hundredths;
and the share of games in which the side made an unforced error of 0.6 or more from a level or better score.
"""
import collections
import json
import sys


def main():
    acc, least = sys.argv[1], int(sys.argv[2])
    only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
    games = collections.defaultdict(dict)
    for line in open(acc):
        m = json.loads(line)
        games[m['game']][m['ply']] = m
    S = collections.defaultdict(lambda: collections.defaultdict(float))
    for gid, mv in games.items():
        big = collections.defaultdict(bool)
        sides = set()
        for ply, m in mv.items():
            key = (m['team'], m['version'])
            if only and m['team'] not in only:
                continue
            sides.add(key)
            if m['before'] <= -.7:
                continue
            s = S[key]
            s['live'] += 1
            prev = mv.get(ply - 1)
            pe = prev['error'] if prev else 0.
            if pe < .15:
                s['quiet'] += 1
                s['quiet error'] += m['error']
            if m['error'] >= .3:
                if pe >= .3:
                    s['given back'] += 1
                elif pe < .15:
                    s['unforced'] += 1
                    man = {'k': 'king', 'q': 'queen', 'r': 'rook', 'n': 'minor', 'b': 'minor', 'p': 'pawn'}.get(m['man'], 'other')
                    s['u ' + man + (' capture' if m['capture'] else '')] += 1
                    band = 'ahead' if m['before'] > .3 else 'level' if m['before'] >= -.3 else 'behind'
                    s['u ' + band] += 1
                    if m['error'] >= .6:
                        s['unforced 6'] += 1
                        if m['before'] >= -.3:
                            big[key] = True
            band = 'ahead' if m['before'] > .3 else 'level' if m['before'] >= -.3 else 'behind'
            if pe < .15:
                s['n ' + band] += 1
        for key in sides:
            S[key]['games'] += 1
            S[key]['games big'] += big[key]
    order = ('king', 'king capture', 'queen', 'queen capture', 'rook', 'rook capture', 'minor', 'minor capture', 'pawn', 'pawn capture')
    for key, s in sorted(S.items(), key=lambda kv: kv[1]['quiet error'] / max(1., kv[1]['quiet'])):
        if s['live'] < least:
            continue
        live = s['live']
        print(f"{key[0]} v{key[1]}: {int(s['games'])} games, {int(live)} live moves; unforced 0.3+: {100 * s['unforced'] / live:.2f} per 100 (0.6+: {100 * s['unforced 6'] / live:.2f}); "
              f"chances given back: {100 * s['given back'] / live:.2f} per 100; mean error after a quiet opponent move {100 * s['quiet error'] / max(1., s['quiet']):.1f} hundredths; "
              f"games with an unforced 0.6+ from level or better: {100 * s['games big'] / max(1., s['games']):.0f}%")
        print('     by man, per 100: ' + ', '.join(f"{o} {100 * s['u ' + o] / live:.2f}" for o in order))
        print('     by score before: ' + ', '.join(f"{b} {100 * s['u ' + b] / max(1., s['n ' + b]):.1f} per 100 of {int(s['n ' + b])}" for b in ('ahead', 'level', 'behind')))


if __name__ == '__main__':
    main()
