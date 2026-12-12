"""Private visible-piece warnings and an independent referee-only three-ply grader."""
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'vendor/mit-starter'))
import referee

chess = referee.chess
VALUE = (0, 1, 3, 3, 5, 9, 0)


def margin(board, us):
    return sum(value * (len(board.pieces(kind, us)) - len(board.pieces(kind, not us)))
               for kind, value in enumerate(VALUE) if value)


class PrivateView:
    def __init__(self, view, side):
        self.us = side
        self.known = chess.BaseBoard(None)
        self.unknown = 0
        if len(view) != 64:
            raise ValueError('Expected 64 private squares')
        for sq, symbol in enumerate(view):
            if symbol == '?':
                self.unknown |= chess.BB_SQUARES[sq]
            elif symbol != '-':
                self.known.set_piece_at(sq, chess.Piece.from_symbol(symbol))

    def warnings(self, move):
        board = self.known.copy()
        mask = self.unknown
        src, dst = move.from_square, move.to_square
        if mask & chess.BB_SQUARES[dst]:
            raise ValueError(('hidden own destination', move))
        piece = board.remove_piece_at(src)
        victim = board.remove_piece_at(dst)
        if not piece or piece.color != self.us or (victim and victim.color == self.us):
            raise ValueError(('invalid own move', move))
        us = self.us
        credit = VALUE[victim.piece_type] if victim else 0
        if piece.piece_type == chess.PAWN and src % 8 != dst % 8 and not victim:
            captured = dst + (-8 if us else 8)
            mask &= ~chess.BB_SQUARES[captured]
            board.remove_piece_at(captured)
            credit = 1
        if piece.piece_type == chess.KING and abs(dst - src) == 2:
            rook_from = src + (3 if dst > src else -4)
            rook = board.remove_piece_at(rook_from)
            if rook != chess.Piece(chess.ROOK, us):
                raise ValueError(('castling rook missing', move))
            board.set_piece_at((src + dst)//2, rook)
            mask &= ~chess.BB_SQUARES[(src + dst)//2]
        if move.promotion:
            credit += VALUE[move.promotion] - 1
        board.set_piece_at(dst, chess.Piece(move.promotion or piece.piece_type, us))
        exposed = {}
        targets = board.occupied_co[us] & ~(board.kings | board.pawns)
        for to in chess.scan_forward(targets):
            asset = VALUE[board.piece_type_at(to)]
            if asset-credit < 3:
                continue
            attackers = board.attackers_mask(not us, to, board.occupied | mask) & ~board.kings
            for fr in chess.scan_forward(attackers):
                man = board.piece_at(fr)
                if man.piece_type == chess.PAWN and to // 8 in (0, 7):
                    continue
                occupied = board.occupied & ~chess.BB_SQUARES[fr]
                # Captured material at 'to' no longer attacks the opponent king.
                our_pieces = board.occupied_co[us] & ~chess.BB_SQUARES[to]
                king = board.king(not us)
                if king is not None and board.attackers_mask(us, king, occupied | mask) & our_pieces:
                    continue
                can_retake = bool(board.attackers_mask(us, to, occupied) & our_pieces)
                loss = asset - credit - (VALUE[man.piece_type] if can_retake else 0)
                if loss >= 3:
                    exposed[chess.Move(fr, to).uci()] = loss
        return exposed


@contextmanager
def played(board, seen, move):
    board.push(move)
    key = referee.position_key(board)
    seen[key] += 1
    try:
        yield
    finally:
        seen[key] -= 1
        if not seen[key]:
            del seen[key]
        board.pop()


def survived(ending, us):
    return ending[0] in ('1/2-1/2', '1-0' if us else '0-1')


def can_restore(board, seen, us, floor):
    ending = referee.outcome(board, seen)
    if ending:
        return survived(ending, us)
    if board.turn != us:
        raise ValueError('Wrong side to restore the balance')
    actions = referee.fow_moves(board)
    actions.sort(key=lambda m: board.is_capture(m) or bool(m.promotion), reverse=True)
    for move in actions:
        with played(board, seen, move):
            end = referee.outcome(board, seen)
            if survived(end, us) if end else margin(board, us) >= floor:
                return True
    return False


def forecast_grade(board, seen, move):
    us = board.turn
    floor = margin(board, us) - 2
    with played(board, seen, move):
        end = referee.outcome(board, seen)
        if end:
            return dict(clears=survived(end, us), hangsKing=end[1] == 'King capturable' and not survived(end,us),
                        refutation=None, terminal=end)
        for reply in referee.fow_moves(board):
            if not board.is_capture(reply) and not reply.promotion:
                continue
            with played(board, seen, reply):
                if not can_restore(board, seen, us, floor):
                    return dict(clears=False, hangsKing=False, refutation=reply.uci(), terminal=None)
    return dict(clears=True, hangsKing=False, refutation=None, terminal=None)
