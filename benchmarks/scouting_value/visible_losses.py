"""Identify losing replies a defender can rule out from its own observation."""
import chess
from referee import FowBoard


def certified(view, white, ep, legal):
    # Construct solely from the defender's permitted view and move menu.
    visible=FowBoard(None)
    visible.turn=white
    hidden=0
    for sq,c in enumerate(view):
        if c=="?":hidden |= chess.BB_SQUARES[sq]
        elif c!="-":visible.set_piece_at(sq,chess.Piece.from_symbol(c))
    visible.ep_square=ep
    losses=set()
    for name in legal:
        m=chess.Move.from_uci(name)
        # python-chess encodes castling internally via its rights and rook squares.
        if visible.piece_type_at(m.from_square)==chess.KING and abs(m.to_square-m.from_square)==2:
            rank=0 if white else 7
            rook=chess.square(7 if m.to_square>m.from_square else 0,rank)
            visible.castling_rights |= chess.BB_SQUARES[rook]
        visible.push(m)
        king=visible.king(white)
        if king is not None:
            for sq in visible.attackers(not white,king):
                sliding=visible.piece_type_at(sq) in (chess.QUEEN,chess.ROOK,chess.BISHOP)
                if not sliding or not (chess.between(sq,king)&hidden):
                    losses.add(name)
                    break
        visible.pop()
    return losses
