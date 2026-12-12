#!/usr/bin/env python3
"""The top teams side by side, from their games against each other (true boards).

  python arena_teams.py DIR          (DIR as written by arena_fetch_field.py; needs python-chess)

Per team, over its games in DIR: games and score; seconds used per move; from its move 16 on, how often its
unattacked king stepped onto a square attacked only by men it could not see (and what stepping at random
would have given); how often it survived a turn that began with its king attacked by an unseen man; how
often it made such an attack; men left where two or more points could be won, per game, and how many of
the other side's such men it took at once; and how its lost games ended.
"""
import collections
import json
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_sides import hanging, king_steps, to_board  # noqa: E402


def main():
    folder = sys.argv[1]
    meta = json.load(open(folder + '/meta.json'))
    rank = {p['name']: p['rank'] for p in meta['leaderboard']}
    stats = collections.defaultdict(collections.Counter)
    for row in meta['games']:
        path = f"{folder}/games/{row['id']}.json"
        if not os.path.exists(path):
            continue
        game = json.load(open(path))
        frames = game['frames']
        if isinstance(frames, str):
            frames = json.loads(frames)
        n = len(frames) - 1
        names = {True: row['white'], False: row['black']}
        for white in (True, False):
            s = stats[names[white]]
            s['games'] += 1
            s['points'] += .5 if row['result'] == '1/2-1/2' else float((row['result'] == '1-0') == white)
            clocks = frames[-1].get('clocks') or [0, 0]
            own_moves = (n + 1) // 2 if white else n // 2
            s['seconds'] += 180 + 2 * own_moves - clocks[0 if white else 1]
            s['own moves'] += own_moves
        for i in range(1, n + 1):
            white = i % 2 == 1
            s, other = stats[names[white]], stats[names[not white]]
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
                    s['unseen attacks faced'] += 1
                    s['unseen attacks survived'] += not lost
                    other['unseen attacks made'] += 1
                if lost:
                    s['lost: king attacked'] += 1
            else:
                if lost:
                    s['lost: walked in'] += 1
                if (i + 1) // 2 > 15:
                    steps, secret = king_steps(before, side, view)
                    if frm == king and to in steps:
                        s['king steps'] += 1
                        s['onto mines'] += to in secret
                        s['at random'] += len(secret) / len(steps)
            if lost:
                continue
            was, now = hanging(before, side), hanging(after, side)
            fresh = {sq: v for sq, v in now.items() if sq == to or sq not in was}
            if fresh:
                square = max(fresh.items(), key=lambda kv: kv[1][0])[0]
                s['en prise'] += 1
                if i + 1 <= n:
                    other['chances to take'] += 1
                    other['taken'] += chess.parse_square(frames[i + 1]['move'][2:4]) == square
    print('team (rank)                games  score  s/move  king steps onto mines (random)   unseen attacks: faced survived made/game   en prise/game  takes   lost: walked in / attacked')
    for name, s in sorted(stats.items(), key=lambda kv: rank.get(kv[0], 99)):
        g = s['games']
        if g < 10:
            continue
        print(f"{name[:22]:22s} ({rank.get(name, 0):2d}) {g:5d} {s['points'] / g:6.1%} {s['seconds'] / max(s['own moves'], 1):6.1f}   "
              f"{s['onto mines']:3d} of {s['king steps']:4d} = {s['onto mines'] / max(s['king steps'], 1):5.1%} ({s['at random'] / max(s['king steps'], 1):5.1%})      "
              f"{s['unseen attacks faced'] / g:5.2f} {s['unseen attacks survived'] / max(s['unseen attacks faced'], 1):6.1%} {s['unseen attacks made'] / g:6.2f}        "
              f"{s['en prise'] / g:5.2f}  {s['taken'] / max(s['chances to take'], 1):6.1%}   {s['lost: walked in']:3d} / {s['lost: king attacked']:3d}")


if __name__ == '__main__':
    main()
