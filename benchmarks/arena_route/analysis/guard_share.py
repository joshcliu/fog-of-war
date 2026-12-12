#!/usr/bin/env python3
"""How often each team leaves its pieces unguarded, and what that costs, from saved games.

  python guard_share.py DIR [DIR ...] [--min-games N] [--teams A,B] [--from-ply 20]

After each of a team's own moves (from ply 20 on by default), every knight, bishop, rook and queen of its own is
counted as guarded (another man of its own attacks its square) or not, and as taken by the reply or not, with
whether the taker was in the team's view after its move. Per team: share of piece-turns unguarded (minor, rook,
queen), unguarded pieces per position, points lost per game to the reply's capture of an unguarded piece (all,
and by unseen takers), the same for guarded pieces taken by a cheaper man, and score. Reads saved files only.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402

V = {'n': 3, 'b': 3, 'r': 5, 'q': 9, 'p': 1, 'k': 0}
KIND = {'n': 'minor', 'b': 'minor', 'r': 'rook', 'q': 'queen'}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams, low, start = None, 20, 20
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--min-games':
            low = int(sys.argv[i + 1])
        if a == '--from-ply':
            start = int(sys.argv[i + 1])
    T = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        fr = g['frames']
        n = len(fr)
        res = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[g['result']]
        for colour in ('white', 'black'):
            name = g[colour]
            if teams and name not in teams:
                continue
            white = colour == 'white'
            ver = g.get(colour + 'Version')
            c = T[f"{name} v{ver}" if ver is not None else name]
            c['games'] += 1
            c['score'] += res if white else 1. - res
            col = chess.WHITE if white else chess.BLACK
            for i in range(max(start, 1), n - 1):
                if (i % 2 == 1) != white:
                    continue                      # frames after this team's own move
                text = fr[i]['board']
                b = to_board(text, not white)
                view = fr[i].get(colour) or ''
                nxt = fr[i + 1]
                mv = nxt.get('move') or ''
                to = chess.parse_square(mv[2:4]) if len(mv) >= 4 else -1
                frm = chess.parse_square(mv[0:2]) if len(mv) >= 4 else -1
                c['positions'] += 1
                for s in range(64):
                    ch = text[s]
                    if not ch.isalpha() or ch.isupper() != white or ch.lower() not in KIND:
                        continue
                    kind = KIND[ch.lower()]
                    guarded = bool(b.attackers(col, s))
                    tag = ('guarded ' if guarded else 'unguarded ') + kind
                    c['turns ' + kind] += 1
                    c[tag] += 1
                    c['unguarded any'] += not guarded
                    if to == s:
                        taker = text[frm].lower() if 0 <= frm < 64 and text[frm].isalpha() else '?'
                        unseen = bool(view) and view[frm] == '?'
                        if not guarded:
                            c['lost unguarded'] += V[ch.lower()]
                            c['lost unguarded unseen'] += V[ch.lower()] * unseen
                            c['taken ' + tag] += 1
                        elif V.get(taker, 9) < V[ch.lower()]:
                            c['lost guarded cheaper'] += V[ch.lower()] - V.get(taker, 0)
                            c['lost guarded cheaper unseen'] += (V[ch.lower()] - V.get(taker, 0)) * unseen
    print("Per team: games, score | piece-turns unguarded: minor, rook, queen | unguarded pieces a position | points lost a game to the reply taking an unguarded piece (by unseen takers) | to a cheaper man taking a guarded piece (unseen) | unguarded piece taken at the reply: minor, rook, queen")
    for key in sorted((k for k in T if T[k]['games'] >= low), key=lambda k: -T[k]['score'] / T[k]['games']):
        c = T[key]
        n = c['games']

        def sh(a, b):
            return f"{100 * c[a] / c[b]:4.1f}%" if c[b] else '  -  '
        print(f"  {key:26s} {n:4d} {100 * c['score'] / n:5.1f}% | {sh('unguarded minor', 'turns minor')} {sh('unguarded rook', 'turns rook')} {sh('unguarded queen', 'turns queen')} | {c['unguarded any'] / max(1, c['positions']):.2f} | {c['lost unguarded'] / n:4.2f} ({c['lost unguarded unseen'] / n:4.2f}) | {c['lost guarded cheaper'] / n:4.2f} ({c['lost guarded cheaper unseen'] / n:4.2f}) | {sh('taken unguarded minor', 'unguarded minor')} {sh('taken unguarded rook', 'unguarded rook')} {sh('taken unguarded queen', 'unguarded queen')}")


if __name__ == '__main__':
    main()
