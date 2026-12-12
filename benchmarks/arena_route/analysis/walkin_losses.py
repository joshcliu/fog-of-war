#!/usr/bin/env python3
"""Games lost by leaving the king capturable when it was not attacked before the move: what was at stake and
what the bot's own belief said about the move.

  python walkin_losses.py RUN [RUN ...] [--arms B0,R] [--list]

For both sides of every game in the runs: how each lost game ended (the king was already attacked and stayed
capturable / it was not attacked and the loser's own move left it capturable), and for the second kind the
material balance from the loser's side before the move and whether the king itself moved. For the candidate
(whose worker logs its measurements) also what it knew at that move: the chance of losing the king at once that
the whole weighted belief gave the move it played, the chance on the search's own boards, the lowest chance any
move had, the rank of the true board in the belief and the number of boards.
"""
import argparse
import collections
import glob
import gzip
import json
import os
import sys

import chess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arena_sides import to_board  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def material(board, side):
    return sum(v * (len(board.pieces(p, side)) - len(board.pieces(p, not side))) for p, v in VALUE.items())


def band(x, edges, labels):
    for e, label in zip(edges, labels):
        if x <= e:
            return label
    return labels[-1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+')
    parser.add_argument('--arms', default='')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()
    arms = set(args.arms.split(',')) if args.arms else None
    ends = collections.defaultdict(collections.Counter)
    lead = collections.defaultdict(collections.Counter)
    known = collections.defaultdict(collections.Counter)
    listed = []
    for run in args.runs:
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            arm, pair, color = os.path.basename(path)[:-len('.json.gz')].rsplit('-', 2)
            if arms and arm not in arms:
                continue
            game = json.load(gzip.open(path, 'rt'))
            frames = game['frames']
            n = len(frames) - 1
            candidate_white = color == 'white'
            for who in ('candidate', 'opponent'):
                ends[who]['games'] += 1
            if game['result'] == '1/2-1/2':
                ends['candidate']['drawn'] += 1
                ends['opponent']['drawn'] += 1
                continue
            loser_white = game['result'] == '0-1'
            who = 'candidate' if loser_white == candidate_white else 'opponent'
            ends[who]['lost'] += 1
            # the loser's last move
            last = n if (n % 2 == 1) == loser_white else n - 1
            if last < 1:
                ends[who]['lost: other'] += 1
                continue
            side = chess.WHITE if loser_white else chess.BLACK
            before = to_board(frames[last - 1]['board'], loser_white)
            after = to_board(frames[last]['board'], not loser_white)
            view = frames[last - 1]['white' if loser_white else 'black']
            move = frames[last]['move']
            frm, to = chess.parse_square(move[:2]), chess.parse_square(move[2:4])
            king = before.king(side)
            king_after = after.king(side)
            if king is None or king_after is None or not after.is_attacked_by(not side, king_after):
                ends[who]['lost: other'] += 1
                continue
            attackers = list(before.attackers(not side, king))
            if attackers:
                seen = any(view[a] != '?' for a in attackers)
                ends[who]['lost: king was attacked' + (' by a man it saw' if seen else ' only by unseen men')] += 1
                continue
            ends[who]['lost: own move left the king capturable'] += 1
            stepped = frm == king
            ends[who]['  of which the king moved'] += stepped
            hitters = list(after.attackers(not side, king_after))
            view_after = frames[last]['white' if loser_white else 'black']
            ends[who]['  of which every capturer was unseen before the move'] += not any(view[a] != '?' for a in hitters)
            m = material(before, side)
            lead[who][band(m, (-5, -2, 1, 4), ('behind by 5 or more', 'behind by 2 to 4', 'level (-1 to +1)', 'ahead by 2 to 4', 'ahead by 5 or more'))] += 1
            row = dict(run=os.path.basename(run), arm=arm, pair=pair, color=color, who=who, ply=last, move=move, material=m, stepped=stepped)
            if who == 'candidate':
                metrics_path = f'{run}/metrics/{arm}-{pair}-{color}.candidate.jsonl'
                rows = [json.loads(line) for line in open(metrics_path) if line.strip()] if os.path.exists(metrics_path) else []
                rows = [r for r in rows if r.get('choice') == move]
                r = rows[-1] if rows else None
                if r is None:
                    known[who]['no metrics'] += 1
                else:
                    whole, sample, least = r.get('kingRiskWhole'), r.get('kingRiskSample'), r.get('kingRiskLeast')
                    edges, labels = (0., .01, .03, .1), ('0', 'up to 1%', '1% to 3%', '3% to 10%', 'over 10%')
                    if whole is not None:
                        known[who]['whole belief: ' + band(whole, edges, labels)] += 1
                        known[who]['search boards: ' + band(sample or 0., edges, labels)] += 1
                        known[who]['safest move: ' + band(least or 0., edges, labels)] += 1
                    rank, boards = r.get('truthBeliefRank'), r.get('positions')
                    if rank is not None:
                        known[who]['true board: ' + ('not in the belief' if rank < 0 else band(rank, (127, 255, 1999), ('rank up to 128', 'rank 129-256', 'rank 257-2000', 'rank over 2000')))] += 1
                    if boards is not None:
                        known[who]['boards: ' + band(boards, (100, 10000), ('up to 100', '101 to 10,000', 'over 10,000'))] += 1
                    row.update(whole=whole, sample=sample, least=least, rank=rank, boards=boards, roots=r.get('rootWorlds'),
                               value=r.get('kingValueSearched'), override=r.get('kingOverride'), bank=r.get('bank'))
            listed.append(row)
    for who in ('candidate', 'opponent'):
        e = ends[who]
        print(f"{who}: {e['games']} games, lost {e['lost']}, drawn {e['drawn']}")
        for key in sorted(k for k in e if k.startswith('lost: ') or k.startswith('  ')):
            print(f'   {key:60s} {e[key]:4d}')
        total = sum(lead[who].values())
        print('   material before the move that left the king capturable: ' + ', '.join(f'{k} {v} ({v / max(total, 1):.0%})' for k, v in sorted(lead[who].items())))
        if known[who]:
            for prefix in ('whole belief: ', 'search boards: ', 'safest move: ', 'true board: ', 'boards: '):
                print(f'   {prefix}' + ', '.join(f'{k[len(prefix):]} {v}' for k, v in sorted(known[who].items()) if k.startswith(prefix)))
    if args.list:
        for row in listed:
            print(json.dumps(row))


if __name__ == '__main__':
    main()
