#!/usr/bin/env python3
"""Threats to win a piece: how often the defender cannot see them, and how often it lets them stand.

  python piece_threats.py DIR [DIR ...] [--min-games N] [--teams A,B] [--from-ply 10]

After a move by side A, a knight, bishop, rook or queen X of side D is under threat if some man of A attacks it
and either X is unguarded by D or A's cheapest attacker is worth two points or more less than X (king excepted as
an attacker of a guarded man). A threat is new if the same man X was not under threat after A's previous move.
It is unseen if every attacker of X stands on a square D cannot see after A's move; seen if D sees one.
Stands: after D's reply X is still on its square and still under threat. Taken: A's next move captures it there.
Games whose king is taken at once are left in (the reply ends the game: neither stands nor taken).
Per team as A: games, score, new unseen threats a game and the share that stand and that are taken, points so won a
game; the same for seen threats; and, as D, the share of unseen threats it lets stand. Reads saved files only.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402

V = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 99}


def threats(b, a_white):
    """{square of D's man: (value, attackers)} under threat from A."""
    A, D = (chess.WHITE, chess.BLACK) if a_white else (chess.BLACK, chess.WHITE)
    out = {}
    for kind in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        for s in b.pieces(kind, D):
            att = list(b.attackers(A, s))
            if not att:
                continue
            v = V[chess.piece_symbol(kind)]
            guarded = bool(b.attackers(D, s))
            cheapest = min(V[b.piece_at(x).symbol().lower()] for x in att)
            if not guarded or cheapest <= v - 2:
                out[s] = (v, att)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams, low, start = None, 20, 10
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
        key = {}
        for colour in ('white', 'black'):
            ver = g.get(colour + 'Version')
            key[colour] = f"{g[colour]} v{ver}" if ver is not None else g[colour]
            if not teams or g[colour] in teams:
                T[key[colour]]['games'] += 1
                T[key[colour]]['score'] += res if colour == 'white' else 1. - res
        prev = {True: {}, False: {}}
        for i in range(1, n - 2):
            a_white = i % 2 == 1
            a, d = ('white', 'black') if a_white else ('black', 'white')
            now = threats(to_board(fr[i]['board'], not a_white), a_white)
            # the same man: D's man now on s stood on s after A's previous move too (D's own move may have moved it there)
            lm = fr[i - 1].get('move') or ''
            moved_to = chess.parse_square(lm[2:4]) if len(lm) >= 4 else -1
            fresh = {s: t for s, t in now.items() if s not in prev[a_white] or s == moved_to}
            prev[a_white] = now
            if i < start or not fresh:
                continue
            view = fr[i].get(d)
            if not view:
                continue
            after = threats(to_board(fr[i + 1]['board'], a_white), a_white)
            nm = fr[i + 2].get('move') or ''
            take = chess.parse_square(nm[2:4]) if len(nm) >= 4 else -1
            m = fr[i].get('move') or ''
            own_to = chess.parse_square(m[2:4]) if len(m) >= 4 else -1
            for s, (v, att) in fresh.items():
                unseen = all(view[x] == '?' for x in att)
                tag = 'unseen' if unseen else 'seen'
                same = fr[i + 1]['board'][s] == fr[i]['board'][s]
                stands = same and s in after
                taken = stands and take == s
                by_d = s == moved_to
                # what the reply won instead: an exchange elsewhere is not looked at
                if not teams or g[a] in teams:
                    c = T[key[a]]
                    c[tag] += 1
                    c[tag + ' stands'] += stands
                    c[tag + ' taken'] += taken
                    c[tag + ' points'] += v * taken
                    c[tag + ' value'] += v
                    c[tag + ' walked'] += by_d
                    c[tag + ' by us'] += not by_d
                    c[tag + ' by us stands'] += stands and not by_d
                if not teams or g[d] in teams:
                    c = T[key[d]]
                    c['faced ' + tag] += 1
                    c['faced ' + tag + ' stands'] += stands
                    c['faced by them ' + tag] += not by_d
                    c['faced by them ' + tag + ' stands'] += stands and not by_d
                    c['lost ' + tag + ' points'] += v * taken

    def sh(c, x, y):
        return f"{100 * c[x] / c[y]:3.0f}%" if c[y] else ' - '
    print("Per team: games, score | UNSEEN threats a game (D walked into / A made), stand, taken, points won a game | SEEN: a game, stand, taken, points | as defender, threats the other side made: unseen a game, let stand; seen a game, let stand | points lost a game unseen, seen")
    for k in sorted((k for k in T if T[k]['games'] >= low), key=lambda k: -T[k]['score'] / T[k]['games']):
        c = T[k]
        n = c['games']
        print(f"  {k:24s} {n:4d} {100 * c['score'] / n:5.1f}% | {c['unseen'] / n:5.2f} ({c['unseen walked'] / n:4.2f}/{c['unseen by us'] / n:4.2f}) made ones stand {sh(c, 'unseen by us stands', 'unseen by us')} all stand {sh(c, 'unseen stands', 'unseen')} taken {sh(c, 'unseen taken', 'unseen')} {c['unseen points'] / n:5.2f} | {c['seen'] / n:5.2f} made ones stand {sh(c, 'seen by us stands', 'seen by us')} taken {sh(c, 'seen taken', 'seen')} {c['seen points'] / n:5.2f} | {c['faced by them unseen'] / n:4.2f} {sh(c, 'faced by them unseen stands', 'faced by them unseen')}; {c['faced by them seen'] / n:4.2f} {sh(c, 'faced by them seen stands', 'faced by them seen')} | {c['lost unseen points'] / n:5.2f} {c['lost seen points'] / n:5.2f}")


if __name__ == '__main__':
    main()
