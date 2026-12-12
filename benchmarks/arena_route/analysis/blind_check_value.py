#!/usr/bin/env python3
"""What an attack on the king from the fog is worth: how often it is given and how often it goes unanswered.

  python blind_check_value.py DIR [DIR ...] [--teams A,B] [--min-games N] [--versus]

A blind check: after a side's move, the other side's king is attacked and none of the attackers is in that
side's view. It is unanswered if the reply leaves the king capturable (the arena ends the game there). Per team
as the attacker: games, blind checks given per game, share unanswered, the same with material within two
points before the check and when three or more ahead; games won by an unanswered blind check per 100 games.
Per team as the defender: blind checks faced per game and the share it answered. Reads saved files only.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402

V = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 0}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams, min_games, versus = None, 20, '--versus' in sys.argv
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--min-games':
            min_games = int(sys.argv[i + 1])
    T = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        fr = g['frames']
        n = len(fr)
        keys = {}
        for colour in ('white', 'black'):
            name = g[colour]
            ver = g.get(colour + 'Version')
            other = g['black' if colour == 'white' else 'white']
            keys[colour] = f"{name} against {other}" if versus else (f"{name} v{ver}" if ver is not None else name)
            if not teams or name in teams:
                T[keys[colour]]['games'] += 1
        ended = g.get('reason') == 'King capturable' and g['result'] in ('1-0', '0-1')
        for i in range(1, n):
            white = i % 2 == 1               # the side that moved at frame i
            a, d = ('white', 'black') if white else ('black', 'white')
            board = fr[i]['board']
            k = board.find('k' if white else 'K')
            view = fr[i].get(d)
            if k < 0 or not view:
                continue
            att = list(to_board(board, not white).attackers(chess.WHITE if white else chess.BLACK, k))
            if not att:
                continue
            blind = all(view[s] == '?' for s in att)
            # unanswered: the reply is the last frame, the game ended by king capturable and the defender lost
            unanswered = ended and i + 1 == n - 1 and ((g['result'] == '1-0') == white)
            if i == n - 1:
                continue                     # the mover's own king fell on this move or the game ended otherwise
            mat = sum(V[c.lower()] * (1 if c.isupper() == white else -1) for c in fr[i - 1]['board'] if c.isalpha())
            tag = 'blind' if blind else 'seen'
            for key, role, ok in ((keys[a], 'gave', not teams or g[a] in teams), (keys[d], 'faced', not teams or g[d] in teams)):
                if not ok:
                    continue
                c = T[key]
                c[f'{role} {tag}'] += 1
                c[f'{role} {tag} unanswered'] += unanswered
                if role == 'gave' and blind:
                    band = 'level' if abs(mat) <= 2 else 'ahead' if mat >= 3 else 'behind'
                    c[f'gave blind {band}'] += 1
                    c[f'gave blind {band} unanswered'] += unanswered
    order = sorted((k for k in T if T[k]['games'] >= min_games), key=lambda k: -T[k]['gave blind unanswered'] / T[k]['games'])
    print("Per team: games | blind checks GIVEN per game, unanswered share; at level material (n, unanswered); three or more ahead; behind | games won by an unanswered blind check per 100 | seen checks given per game, unanswered | blind checks FACED per game, answered share | seen checks faced per game, answered share")

    def share(c, a, b):
        return f"{100 * c[a] / c[b]:3.0f}%" if c[b] else "  - "
    for key in order:
        c = T[key]
        n = c['games']
        print(f"  {key:32s} {n:4d} | {c['gave blind'] / n:4.2f} {share(c, 'gave blind unanswered', 'gave blind')}; level {c['gave blind level']:3d} {share(c, 'gave blind level unanswered', 'gave blind level')}; ahead {c['gave blind ahead']:3d} {share(c, 'gave blind ahead unanswered', 'gave blind ahead')}; behind {c['gave blind behind']:3d} {share(c, 'gave blind behind unanswered', 'gave blind behind')} | {100 * c['gave blind unanswered'] / n:5.1f} | {c['gave seen'] / n:4.2f} {share(c, 'gave seen unanswered', 'gave seen')} | {c['faced blind'] / n:4.2f} {100 - 100 * c['faced blind unanswered'] / max(1, c['faced blind']):3.0f}% | {c['faced seen'] / n:4.2f} {100 - 100 * c['faced seen unanswered'] / max(1, c['faced seen']):3.0f}%")


if __name__ == '__main__':
    main()
