#!/usr/bin/env python3
"""Candidate and opponent of a study run measured the way arena_teams.py measures the arena's teams.

  python study_sides.py RUN [RUN ...]        (needs python-chess; arena_sides.py beside it)

Per run and arm, for the candidate and for the opponent, per game: unseen attacks on the enemy king made,
such attacks faced and the share survived, men left where two or more points could be won; from each
side's move 16 on, how often its unattacked king stepped onto a square attacked only by men it could not
see (and what stepping at random would give); and how its lost games ended (walked in / king attacked).
Compare with results/arena-route/arena-2026-11-29/field/teams.txt.
"""
import collections
import glob
import gzip
import json
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_sides import hanging, king_steps, to_board  # noqa: E402


def main():
    for run in sys.argv[1:]:
        stats = collections.defaultdict(collections.Counter)
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            arm, _, color = os.path.basename(path)[:-len('.json.gz')].rsplit('-', 2)
            game = json.load(gzip.open(path, 'rt'))
            frames = game['frames']
            n = len(frames) - 1
            candidate_white = color == 'white'
            for white in (True, False):
                s = stats[(arm, 'candidate' if white == candidate_white else 'opponent')]
                s['games'] += 1
                s['points'] += .5 if game['result'] == '1/2-1/2' else float((game['result'] == '1-0') == white)
            for i in range(1, n + 1):
                white = i % 2 == 1
                who = 'candidate' if white == candidate_white else 'opponent'
                s, other = stats[(arm, who)], stats[(arm, 'opponent' if who == 'candidate' else 'candidate')]
                side = chess.WHITE if white else chess.BLACK
                view = frames[i - 1]['white' if white else 'black']
                before = to_board(frames[i - 1]['board'], white)
                after = to_board(frames[i]['board'], not white)
                move = frames[i]['move']
                frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
                king = before.king(side)
                if king is None:
                    continue
                attackers = list(before.attackers(not side, king))
                king_after = after.king(side)
                lost = king_after is not None and after.is_attacked_by(not side, king_after)
                if attackers:
                    if not any(view[a] != '?' for a in attackers):
                        s['faced'] += 1
                        s['survived'] += not lost
                        other['made'] += 1
                    s['lost: king attacked'] += lost
                else:
                    s['lost: walked in'] += lost
                    if (i + 1) // 2 > 15:
                        steps, secret = king_steps(before, side, view)
                        if frm == king and to in steps:
                            s['king steps'] += 1
                            s['onto mines'] += to in secret
                            s['at random'] += len(secret) / len(steps)
                if lost:
                    continue
                was, now = hanging(before, side), hanging(after, side)
                s['en prise'] += any(sq == to or sq not in was for sq in now)
        print(run)
        print('   arm   side       games  score   unseen king attacks made  faced  survived   king steps onto mines (random)   en prise/game   lost: walked in / attacked')
        for (arm, who), s in sorted(stats.items()):
            g = s['games']
            print(f"   {arm:5s} {who:9s} {g:5d} {s['points'] / g:6.1%}   {s['made'] / g:10.2f} {s['faced'] / g:15.2f} {s['survived'] / max(s['faced'], 1):8.1%}   "
                  f"{s['onto mines']:4d} of {s['king steps']:5d} = {s['onto mines'] / max(s['king steps'], 1):5.1%} ({s['at random'] / max(s['king steps'], 1):5.1%})   "
                  f"{s['en prise'] / g:8.2f}        {s['lost: walked in']:4d} / {s['lost: king attacked']:4d}")


if __name__ == '__main__':
    main()
