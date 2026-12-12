"""Exact current-view king-loss certificates, not a hidden-board evaluator.

No referee board or learned weights enter this module. Unknown ray squares
prevent a sliding-attack certificate. Absence of a certificate is NOT safety.
The caller supplies legal actions derived from its authentic private stream.
This module is experimental and is not wired into any playing policy.
"""
from dataclasses import dataclass

import chess


@dataclass(frozen=True)
class Certificate:
    move: str
    known_after: str
    attackers: tuple[str, ...]

    @property
    def certified_loss(self):
        return bool(self.attackers)


def certify(view: str, side: bool, uci: str, legal_moves: tuple[str, ...]) -> Certificate:
    if len(view) != 64 or any(c not in '?-PNBRQKpnbrqk' for c in view):
        raise ValueError('Expected one private 64-square observation')
    if type(side) is not bool or uci not in legal_moves:
        raise ValueError('Expected an own legal action')
    king_symbol = 'K' if side else 'k'
    if view.count(king_symbol) != 1:
        raise ValueError('Private observation must contain our king')
    move = chess.Move.from_uci(uci)
    piece = view[move.from_square]
    if piece in '?-' or piece.isupper() != side or view[move.to_square] == '?':
        raise ValueError('Own source and legal destination must be visible')
    target = view[move.to_square]
    if target != '-' and target.isupper() == side:
        raise ValueError('Legal move cannot capture our piece')
    known = list(view)
    known[move.from_square] = '-'
    if piece.lower() == 'p' and chess.square_file(move.from_square) != chess.square_file(move.to_square) and target == '-':
        victim = move.to_square + (-8 if side else 8)
        if view[victim] != ('p' if side else 'P'):
            raise ValueError('Private en-passant victim must be observed')
        known[victim] = '-'
    if piece.lower() == 'k' and abs(move.to_square - move.from_square) == 2:
        rank = 0 if side else 7
        kingside = move.to_square > move.from_square
        rook_from = chess.square(7 if kingside else 0, rank)
        rook_to = chess.square(5 if kingside else 3, rank)
        if move.from_square != chess.square(4, rank) or view[rook_from] != ('R' if side else 'r') or view[rook_to] != '-':
            raise ValueError('Invalid private castling transition')
        known[rook_from] = '-'
        known[rook_to] = 'R' if side else 'r'
    if move.promotion:
        if piece.lower() != 'p' or move.promotion not in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT):
            raise ValueError('Invalid promotion')
        piece = chess.piece_symbol(move.promotion)
        piece = piece.upper() if side else piece
    known[move.to_square] = piece
    king = known.index(king_symbol)
    kf, kr = chess.square_file(king), chess.square_rank(king)
    attackers = []
    for square, symbol in enumerate(known):
        if symbol in '?-' or symbol.isupper() == side:
            continue
        sf, sr = chess.square_file(square), chess.square_rank(square)
        df, dr = kf-sf, kr-sr
        kind = symbol.lower()
        attack = False
        if kind == 'p':
            attack = abs(df) == 1 and dr == (1 if symbol.isupper() else -1)
        elif kind == 'n':
            attack = sorted((abs(df), abs(dr))) == [1, 2]
        elif kind == 'k':
            attack = max(abs(df), abs(dr)) == 1
        else:
            straight = (df == 0) != (dr == 0)
            diagonal = abs(df) == abs(dr) and df != 0
            aligned = (kind in 'rq' and straight) or (kind in 'bq' and diagonal)
            if aligned:
                # Any hidden square may contain a blocker; do not assume empty.
                attack = all(known[s] == '-' for s in chess.SquareSet(chess.between(square, king)))
        if attack:
            attackers.append(chess.square_name(square))
    return Certificate(uci, ''.join(known), tuple(attackers))
