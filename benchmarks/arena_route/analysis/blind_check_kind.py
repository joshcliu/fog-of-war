#!/usr/bin/env python3
"""Which attacks on the king from the fog go unanswered: by when the defender last saw the attacking man.

  python blind_check_kind.py DIR [DIR ...] [--teams A,B] [--defenders A,B] [--by-team] [--min 20]

A blind check as in blind_check_value.py (after a side's move the other king is attacked and no attacker is in
the defender's view). Each is classed by how recently any of its attackers stood in the defender's view, tracing
the man back through its own moves: 1 = on the frame just before the checking move (the defender watched it
leave), 2-6, 7-12 plies before, or not within 12 plies. Also by the attacker's kind and whether the check was
given by the man that moved or uncovered by it. Reads saved files only.
--teams limits the attackers, --defenders the defenders (team names); --by-team prints a line per attacker.
"""
import collections
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_blind_exposure import games_in, to_board  # noqa: E402

FILES = 'abcdefgh'


def sq(name):
    return FILES.index(name[0]) + 8 * (int(name[1]) - 1)


def last_seen(fr, i, s, d):
    """Plies before frame i at which the man now on s was last in d's view (1 = the frame before), up to 12; else 99."""
    cur = s
    for t in range(i - 1, max(-1, i - 13), -1):
        mv = fr[t + 1].get('move') or ''
        if (i - (t + 1)) % 2 == 0 and len(mv) >= 4 and sq(mv[2:4]) == cur:   # one of the attacker's side's moves
            cur = sq(mv[0:2])
        view = fr[t].get(d)
        if view and view[cur] != '?':
            return i - t
    return 99


def band(n):
    return 'watched leave (1)' if n == 1 else 'seen 2-6 plies ago' if n <= 6 else 'seen 7-12 plies ago' if n <= 12 else 'not seen in 12 plies'


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    dirs = [a for a in args if os.path.isdir(a)]
    teams = defenders = None
    by_team = '--by-team' in sys.argv
    low = 20
    for i, a in enumerate(sys.argv):
        if a == '--teams':
            teams = set(sys.argv[i + 1].split(','))
        if a == '--defenders':
            defenders = set(sys.argv[i + 1].split(','))
        if a == '--min':
            low = int(sys.argv[i + 1])
    T = collections.defaultdict(collections.Counter)
    for g in games_in(dirs):
        fr = g['frames']
        n = len(fr)
        ended = g.get('reason') == 'King capturable' and g['result'] in ('1-0', '0-1')
        for i in range(1, n - 1):
            white = i % 2 == 1
            a, d = ('white', 'black') if white else ('black', 'white')
            if (teams and g[a] not in teams) or (defenders and g[d] not in defenders):
                continue
            board = fr[i]['board']
            k = board.find('k' if white else 'K')
            view = fr[i].get(d)
            if k < 0 or not view:
                continue
            att = list(to_board(board, not white).attackers(chess.WHITE if white else chess.BLACK, k))
            if not att or not all(view[s] == '?' for s in att):
                continue
            unanswered = ended and i + 1 == n - 1 and ((g['result'] == '1-0') == white)
            seen = min(last_seen(fr, i, s, d) for s in att)
            mv = fr[i].get('move') or ''
            mover = len(mv) >= 4 and sq(mv[2:4]) in att
            kinds = '+'.join(sorted(board[s].lower() for s in att))
            ply = 'ply 1-39' if i < 40 else 'ply 40-79' if i < 80 else 'ply 80+'
            for key in (['all'] + ([g[a]] if by_team else [])):
                c = T[key]
                for tag in ('total', band(seen), 'by the man that moved' if mover else 'uncovered', 'attacker ' + kinds, ply,
                            ply + ' / ' + ('watched' if seen == 1 else 'not watched')):
                    c[tag] += 1
                    c[tag + ' unanswered'] += unanswered
    for key in sorted(T, key=lambda k: (k != 'all', -T[k]['total'])):
        c = T[key]
        if c['total'] < low:
            continue
        print(f"{key}: {c['total']} blind checks, {100 * c['total unanswered'] / c['total']:.0f}% unanswered")
        for tag in sorted(t for t in c if not t.endswith(' unanswered') and t != 'total'):
            if c[tag] >= (5 if key == 'all' else 8):
                print(f"    {tag:34s} {c[tag]:5d}  unanswered {100 * c[tag + ' unanswered'] / c[tag]:3.0f}%")


if __name__ == '__main__':
    main()
