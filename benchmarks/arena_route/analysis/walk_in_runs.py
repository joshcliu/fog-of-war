#!/usr/bin/env python3
"""Study runs: how often the candidate and its opponent move a piece onto a square attacked by an
enemy piece they cannot see, and how often that piece is hanging and then captured.

  python walk_in_runs.py runs/NAME [ARM ...]
"""
import collections
import glob
import gzip
import json
import sys

sys.path.insert(0, 'src')
import chess  # noqa: E402
from referee import FowBoard  # noqa: E402

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
PIECES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)


def main():
    run, arms = sys.argv[1], set(sys.argv[2:])
    S = collections.defaultdict(collections.Counter)
    for row_path in glob.glob(f'{run}/games/*.row.json'):
        row = json.load(open(row_path))
        if arms and row['arm'] not in arms or row.get('infra'):
            continue
        stem = f"{row['arm']}-{row['pair']:03d}-{row['color']}"
        try:
            frames = json.load(gzip.open(f'{run}/games/{stem}.json.gz', 'rt'))['frames']
        except FileNotFoundError:
            continue
        moves = [f['move'] for f in frames[1:]]
        board = FowBoard()
        for ply, uci in enumerate(moves):
            mover = board.turn
            side = 'white' if mover else 'black'
            who = (row['arm'], 'candidate' if side == row['color'] else 'opponent')
            move = board.parse_uci(uci)
            kind = board.piece_type_at(move.from_square)
            board.push(move)
            if kind not in PIECES or ply < 8 or ply >= 100 or board.piece_at(move.to_square) is None:
                continue
            square = move.to_square
            attackers = list(board.attackers(not mover, square))
            view, truth = frames[ply + 1][side], frames[ply + 1]['board']
            s = S[who]
            s['moves'] += 1
            if not attackers:
                continue
            unseen = all(view[a] != truth[a] for a in attackers)
            defended = bool(board.attackers(mover, square))
            hanging = (not defended) or any(VALUE[board.piece_type_at(a)] < VALUE[kind] for a in attackers)
            taken = ply + 1 < len(moves) and chess.parse_square(moves[ply + 1][2:4]) == square
            tag = 'unseen' if unseen else 'seen'
            s[tag] += 1
            s[tag + ' hanging'] += hanging
            s[tag + ' hanging taken'] += hanging and taken
            s[tag + ' pawns'] += VALUE[kind] if hanging and taken else 0
    print(f"{'arm':12s}{'side':>11s}{'piece moves':>12s}{'onto unseen attack':>20s}{'hanging':>9s}{'hanging and captured':>22s}{'onto seen attack':>18s}{'hanging and captured':>22s}")
    for who in sorted(S):
        s = S[who]
        print(f"{who[0]:12s}{who[1]:>11s}{s['moves']:12d}{100 * s['unseen'] / s['moves']:19.1f}%{100 * s['unseen hanging'] / max(s['unseen'], 1):8.0f}%"
              f"{100 * s['unseen hanging taken'] / s['moves']:21.2f}%{100 * s['seen'] / s['moves']:17.1f}%{100 * s['seen hanging taken'] / s['moves']:21.2f}%")


if __name__ == '__main__':
    main()
