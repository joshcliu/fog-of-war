#!/usr/bin/env python3
"""What happens to the man that moves: is it taken at once, and did we see the taker? By team, from saved replays.

  python arena_capture_risk.py MIN_GAMES DIR [DIR ...] [--only "TEAM,TEAM"] [--against "TEAM,TEAM"]

For every own move (not the king's): the man moved (queen, rook, knight or bishop, pawn), whether the move
captures and what, and whether the opponent's very next move takes the man on its new square. If so: whether the
taker stood on a square the side did not see when it chose the move, and the material of the exchange for the
side (what it took, minus the man lost, plus the taker if the side takes back on the square at once).

Per team and version, for each man and for captures and quiet moves apart:
  moves, share taken at once, share of those takers unseen, mean material of the move (points), and the
  moves that lose two points or more per 100 own moves ("bad trades").
Captures are also split by what was taken against the man that took (less, equal, more).
"""
import collections
import gzip
import json
import os
import sys

VAL = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}
NAME = {'q': 'queen', 'r': 'rook', 'n': 'minor', 'b': 'minor', 'p': 'pawn'}


def games_in(dirs):
    seen = set()
    for d in dirs:
        for f in sorted(os.listdir(d)):
            if f in seen or f in ('fingerprints.json', 'holes.json', 'meta.json') or f.endswith('.row.json'):
                continue
            path = os.path.join(d, f)
            try:
                g = json.load(gzip.open(path, 'rt')) if f.endswith('.json.gz') else json.load(open(path)) if f.endswith('.json') else None
            except (OSError, ValueError):
                continue
            if isinstance(g, dict) and 'frames' in g and g.get('result') in ('1-0', '0-1', '1/2-1/2'):
                seen.add(f)
                yield g


def sq(name):
    return (ord(name[0]) - 97) + 8 * (int(name[1]) - 1)


def main():
    args = sys.argv[1:]
    only = against = None
    if '--only' in args:
        k = args.index('--only'); only = set(args[k + 1].split(',')); del args[k:k + 2]
    if '--against' in args:
        k = args.index('--against'); against = set(args[k + 1].split(',')); del args[k:k + 2]
    least, dirs = int(args[0]), args[1:]
    S = collections.defaultdict(lambda: collections.defaultdict(float))
    for g in games_in(dirs):
        fr = g['frames']; L = len(fr) - 1
        for colour in ('white', 'black'):
            other = 'black' if colour == 'white' else 'white'
            if (only and g[colour] not in only) or (against and g[other] not in against):
                continue
            white = colour == 'white'
            s = S[(g[colour], g.get(colour + 'Version'))]
            s['games'] += 1
            for k in range(L):
                if (k % 2 == 0) != white:
                    continue
                mv = fr[k + 1].get('move')
                if not mv:
                    continue
                text, view = fr[k]['board'], fr[k].get(colour) or ''
                a, b = sq(mv[:2]), sq(mv[2:4])
                man = text[a].lower()
                s['own moves'] += 1
                if man == 'k' or man not in NAME:
                    continue
                target = text[b].lower() if text[b] != '-' else None
                if target == 'k':
                    continue
                gain = VAL[target] if target else 0
                taken = unseen = False
                net = gain
                if k + 2 <= L and fr[k + 2].get('move'):
                    rp = fr[k + 2]['move']
                    ra, rb = sq(rp[:2]), sq(rp[2:4])
                    if rb == b:
                        taken = True
                        unseen = len(view) == 64 and view[ra] == '?'
                        taker = fr[k + 1]['board'][ra].lower()
                        net -= VAL[man]
                        if k + 3 <= L and fr[k + 3].get('move') and sq(fr[k + 3]['move'][2:4]) == b:
                            net += VAL.get(taker, 0)
                rel = ''
                if target:
                    rel = ' of less' if VAL[target] < VAL[man] else ' of equal' if VAL[target] == VAL[man] else ' of more'
                for key in ((NAME[man], 'capture' if target else 'quiet'), (NAME[man], 'capture' + rel) if target else None,
                            ('any man', 'capture' if target else 'quiet')):
                    if key is None:
                        continue
                    t = '|'.join(key)
                    s[t + '|n'] += 1
                    s[t + '|taken'] += taken
                    s[t + '|unseen'] += taken and unseen
                    s[t + '|net'] += net
                    s[t + '|bad'] += net <= -2
                s['bad all'] += net <= -2
                s['bad unseen'] += net <= -2 and unseen
                s['bad queen'] += net <= -2 and man == 'q'
    rows = ['queen|capture', 'queen|capture of less', 'queen|capture of equal', 'queen|quiet', 'rook|capture', 'rook|capture of less', 'rook|quiet',
            'minor|capture', 'minor|capture of less', 'minor|quiet', 'pawn|capture', 'pawn|quiet', 'any man|capture', 'any man|quiet']
    for key, s in sorted(S.items(), key=lambda kv: (kv[0][0], -(kv[0][1] or 0))):
        n = int(s['games'])
        if n < least:
            continue
        own = max(1., s['own moves'])
        print(f"{key[0]} v{key[1]}: {n} games, {int(s['own moves'])} own moves; moves that lose two points or more at once: {100 * s['bad all'] / own:.2f} per 100 "
              f"(taker unseen {100 * s['bad unseen'] / max(1., s['bad all']):.0f}%), with the queen {100 * s['bad queen'] / own:.2f} per 100 = {s['bad queen'] / n:.2f} a game")
        for r in rows:
            m = s[r + '|n']
            if m < 1:
                continue
            a, b = r.split('|')
            print(f"   {a:8s} {b:17s} {int(m):5d} moves ({100 * m / own:5.1f} per 100); taken at once {100 * s[r + '|taken'] / m:5.1f}%"
                  f" (taker unseen {100 * s[r + '|unseen'] / max(1., s[r + '|taken']):3.0f}%); material {s[r + '|net'] / m:+.2f} a move; loses two or more {100 * s[r + '|bad'] / m:5.1f}%")
        print()


if __name__ == '__main__':
    main()
