#!/usr/bin/env python3
"""What standing unguarded costs: material lost on the opponent's next move, by man and by whether it is guarded.

  python loose_hazard.py RUN[:ARM,...] [RUN...]

After every move of a side (the position the opponent replies to), each of that side's men except king and pawns
is put in a class: guarded (another man of the side could take back on its square) or loose, and whether an
enemy man attacks it that the side can see, one it cannot see, or none. Outcome: the opponent's reply takes it,
and the material balance of the exchange on that square (that capture and the immediate recaptures there), in
points lost by the man's side (pawn 1, knight and bishop 3, rook 5, queen 9). Per side (v11, the candidate arms
together), man and class: man-turns, share taken at once, points lost per 100 man-turns. Referee truth; for audit
after the games only. Run next to referee.py.
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard, observation  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
NAME = {chess.KNIGHT: 'minor', chess.BISHOP: 'minor', chess.ROOK: 'rook', chess.QUEEN: 'queen'}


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
                board.push(move)
                if ply + 1 >= len(parsed) or board.king(mover) is None or board.king(not mover) is None:
                    continue
                side = 'candidate' if mover == candidate_white else 'v11'
                view = observation(board, mover)
                reply = parsed[ply + 1]
                band = 'ply <40' if ply < 40 else 'ply 40-79' if ply < 80 else 'ply 80+'
                for square, piece in board.piece_map().items():
                    if piece.color != mover or piece.piece_type not in NAME:
                        continue
                    guarded = bool(board.attackers(mover, square))
                    attackers = list(board.attackers(not mover, square))
                    threat = 'no attacker' if not attackers else 'seen attacker' if any(view[s] != '?' for s in attackers) else 'unseen attacker'
                    taken = reply.to_square == square
                    lost = 0
                    if taken:
                        net, sign, k = 0, 1, ply + 1
                        while k < len(parsed) and captured[k] is not None and parsed[k].to_square == square:
                            net += sign * captured[k]
                            sign, k = -sign, k + 1
                        lost = net
                    for key in ((side, NAME[piece.piece_type], 'guarded' if guarded else 'loose', 'all'),
                                (side, NAME[piece.piece_type], 'guarded' if guarded else 'loose', threat),
                                (side, NAME[piece.piece_type], 'guarded' if guarded else 'loose', band)):
                        c = table[key]
                        c['n'] += 1
                        c['taken'] += taken
                        c['lost'] += lost
    print('side       man    class    attacker / plies     man-turns   taken at once   points lost per 100 man-turns')
    for key in sorted(table):
        c = table[key]
        print(f"{key[0]:10s} {key[1]:6s} {key[2]:8s} {key[3]:18s} {c['n']:9d}   {c['taken']:6d} ({100 * c['taken'] / c['n']:5.2f}%)   {100 * c['lost'] / c['n']:7.2f}")


if __name__ == '__main__':
    main()
