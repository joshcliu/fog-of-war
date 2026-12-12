#!/usr/bin/env python3
"""How often a side captures a man that only looks free: guarded, but by men it cannot see.

  python bait_rate.py RUN[:ARM,...] [RUN...]

At every turn of either side, on the true board, each legal capture of a man other than the king is put in a
class by the guards of the captured man's square after the capture (the enemy men that could take back) and by
what the mover saw before moving:
  free            no guard
  seen guard      at least one guard stood on a square the mover could see
  hidden guard    guards, none of them on a square the mover could see  (the man only looks free)
and by whether the capturer is worth more than the man it takes (a losing capture if it is taken back; pawn 1,
knight and bishop 3, rook 5, queen 9). Per side (v11, the candidate arms together) and class: turns on which
such a capture was on offer, how often one was played, and for those played the material balance of the
exchange on that square (the capture and the immediate recaptures there), in points for the capturing side.
Also by ply for the hidden-guard class. Referee truth; for audit after the games only. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, fow_moves, observation  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}


def main():
    table = collections.defaultdict(collections.Counter)
    for spec in sys.argv[1:]:
        run, _, wanted = spec.partition(':')
        wanted = set(wanted.split(',')) if wanted else None
        for path in sorted(glob.glob(f'{run}/games/*.json.gz')):
            name = path.rsplit('/', 1)[1][:-len('.json.gz')]
            arm, _, color = name.rsplit('-', 2)
            if wanted and arm not in wanted:
                continue
            try:
                game = json.load(gzip.open(path, 'rt'))
            except Exception:
                continue
            moves = [f['move'] for f in game['frames'][1:]]
            candidate_white = color == 'white'
            board = FowBoard()
            parsed, captured = [], []
            for uci in moves:
                move = board.parse_uci(uci)
                victim = board.piece_at(move.to_square)
                parsed.append(move)
                captured.append(VALUE[victim.piece_type] if victim else None)
                board.push(move)
            board = FowBoard()
            for ply, move in enumerate(parsed):
                mover = ply % 2 == 0
                side = 'candidate' if mover == candidate_white else 'v11'
                if board.king(mover) is not None and board.king(not mover) is not None:
                    view = observation(board, mover)
                    offers = collections.defaultdict(list)
                    for option in fow_moves(board):
                        victim = board.piece_at(option.to_square)
                        if not victim or victim.piece_type == chess.KING or victim.color == mover:
                            continue
                        capturer = board.piece_at(option.from_square)
                        after = board.copy(stack=False)
                        after.push(option)
                        guards = list(after.attackers(not mover, option.to_square))
                        kind = 'free' if not guards else 'seen guard' if any(view[s] != '?' for s in guards) else 'hidden guard'
                        losing = VALUE[capturer.piece_type] > VALUE[victim.piece_type] and capturer.piece_type != chess.KING
                        offers[(kind, 'capturer worth more' if losing else 'capturer worth no more')].append(option)
                    band = 'ply <40' if ply < 40 else 'ply 40-79' if ply < 80 else 'ply 80+'
                    for (kind, losing), options in offers.items():
                        keys = [(side, kind, losing, 'all')]
                        if kind == 'hidden guard':
                            keys.append((side, kind, losing, band))
                        played = move in options
                        net = 0
                        if played:
                            # The exchange on that square: this capture and the immediate recaptures there.
                            net, sign, k = 0, 1, ply
                            while k < len(parsed) and captured[k] is not None and parsed[k].to_square == move.to_square:
                                net += sign * captured[k]
                                sign, k = -sign, k + 1
                        for key in keys:
                            c = table[key]
                            c['turns'] += 1
                            c['played'] += played
                            c['net'] += net
                            c['lost'] += played and net < 0
                board.push(move)
    print('side       class         capturer               plies      turns on offer  played (share)   net points per capture played   lost material')
    for key in sorted(table):
        c = table[key]
        side, kind, losing, band = key
        print(f"{side:10s} {kind:13s} {losing:22s} {band:10s} {c['turns']:8d}   {c['played']:6d} ({100 * c['played'] / c['turns']:5.1f}%)   "
              + (f"{c['net'] / c['played']:+6.2f}                     {c['lost']:4d} = {100 * c['lost'] / c['played']:.0f}%" if c['played'] else ''))


if __name__ == '__main__':
    main()
