#!/usr/bin/env python3
"""What did our belief say at the moments our arena games against the top teams turned?

  python arena_belief_join.py DIR CHECK.txt [TOP_N]

DIR as written by arena_fetch.py; CHECK.txt is belief_check's output for the same games in the order of
DIR/meta.json (events from belief_events.py --every 1 --risk). For every exchange that cost us two or more
points (see arena_review.py) and every lost king: was the true board still tracked when we chose the move,
at what rank, and what chance had the belief given to the man being attacked on that square after our move,
or to the move leaving the king capturable. Then the same counted over all games.
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_review import review  # noqa: E402


def band(x):
    return 'under 2%' if x < .02 else '2-10%' if x < .1 else '10-30%' if x < .3 else '30-60%' if x < .6 else '60%+'


def main():
    folder, check = sys.argv[1], sys.argv[2]
    top = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    meta = json.load(open(folder + '/meta.json'))
    rows = [g for g in meta['games'] if g['opponentRank'] <= top]
    turns, men, kings = collections.defaultdict(dict), collections.defaultdict(dict), collections.defaultdict(dict)
    for line in open(check):
        t = line.split()
        if not t:
            continue
        if t[0] == 'Q':
            men[(int(t[1]), t[2])][(int(t[3]), int(t[4]))] = (float(t[7]), float(t[8]), t[5], int(t[6]))
        elif t[0] == 'K':
            kings[(int(t[1]), t[2])][int(t[3])] = (float(t[5]), float(t[6]), int(t[7]))
        elif t[0] not in ('R',) and len(t) >= 9 and t[2] != '-1':
            turns[(int(t[0]), t[1])][int(t[2])] = dict(boards=int(t[3]), found=t[4] == '1', rank=int(t[6]), king_hit=float(t[13]) if len(t) > 13 else None)
    exchange_bands, king_bands = collections.Counter(), collections.Counter()
    tracked = collections.Counter()
    for number, row in enumerate(rows):
        path = f"{folder}/games/{row['id']}.json"
        r = review(json.load(open(path)), row)
        key = (number, row['color'][0])
        outcome = 'WIN ' if r['score'] == 1 else 'LOSS' if r['score'] == 0 else 'DRAW'
        lines = []
        for e in r['events']:
            if e['kind'] != 'lost':
                continue
            ply = e['ply'] - 2                       # our move before their capture, counted from 0
            turn = turns[key].get(ply)
            game = json.load(open(path))
            frames = game['frames'] if not isinstance(game['frames'], str) else json.loads(game['frames'])
            import chess
            square = chess.parse_square(frames[e['ply']]['move'][2:4])
            risk = men[key].get((ply, square))
            state = 'belief gone' if turn is None else ('true board tracked, rank %d of %d' % (turn['rank'], turn['boards']) if turn['found'] else 'true board NOT among %d boards' % turn['boards'])
            share = f"{100 * risk[0]:.0f}% by weight ({100 * risk[1]:.0f}% of boards)" if risk else 'n/a'
            lines.append(f"     ply {e['ply']}: lost {e['piece']} (net {e['swing']}, capturer {'seen' if e['capturer_seen'] else 'unseen'}); {state}; chance the belief gave that it was attacked there: {share}")
            if r['score'] == 0 and risk:
                exchange_bands[band(risk[0])] += 1
                tracked['exchange: tracked' if turn and turn['found'] else 'exchange: not tracked'] += 1
        if r['end'] and r['end']['ours']:
            ply = r['plies'] - 1
            turn = turns[key].get(ply)
            risk = kings[key].get(ply)
            state = 'belief gone' if turn is None else ('true board tracked, rank %d of %d' % (turn['rank'], turn['boards']) if turn['found'] else 'true board NOT among %d boards' % turn['boards'])
            share = f"{100 * risk[0]:.0f}% by weight ({100 * risk[1]:.0f}% of boards)" if risk else 'n/a'
            before = f"; weight on boards with our king already under attack {100 * turn['king_hit']:.0f}%" if turn and turn['king_hit'] is not None else ''
            lines.append(f"     king lost by {r['end']['move']} (lead {r['end']['lead']:+d}, {r['end']['safe_moves']} safe moves): {state}; chance the belief gave that this move loses the king: {share}{before}")
            if risk:
                king_bands[band(risk[0])] += 1
                tracked['king: tracked' if turn and turn['found'] else 'king: not tracked'] += 1
        if lines:
            print(f"{outcome} v{row['version']} {row['color']:5s} vs {row['opponent']} (rank {row['opponentRank']})  {row['id']}")
            print('\n'.join(lines))
    order = ('under 2%', '2-10%', '10-30%', '30-60%', '60%+')
    print()
    print('in the losses, costly exchanges by the chance our belief gave that the man was attacked there:', {k: exchange_bands[k] for k in order})
    print('lost kings by the chance our belief gave that the move loses the king:', {k: king_bands[k] for k in order})
    print(dict(tracked))


if __name__ == '__main__':
    main()
