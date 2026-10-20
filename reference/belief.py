"""Enumerate possible positions; never replace the full set with particles."""
import time

from referee import FowBoard, fow_moves
from belief import Evidence


class BeliefLimit(RuntimeError):
    pass


def key(board):
    # Keep halfmove counters too. Fullmove number is common knowledge.
    return (board.pawns, board.knights, board.bishops, board.rooks, board.queens,
            board.kings, board.occupied_co[0], board.occupied_co[1], board.promoted,
            board.turn, board.castling_rights, board.ep_square,
            board.halfmove_clock, board.fullmove_number)


def survived(board, mover):
    king = board.king(mover)
    return king is not None and board.king(not mover) is not None and not board.is_attacked_by(not mover, king)


class ExactBelief:
    def __init__(self, side, capacity=1_000_000):
        self.side, self.capacity = side, capacity
        board = FowBoard()
        self.positions = {key(board): board}
        self.started = False
        self.own_pending = False
        self.peak = 1
        self.seconds = 0.

    def observe(self, view):
        started = time.perf_counter()
        evidence = Evidence(view, self.side)
        enemy_moved = self.started and not self.own_pending
        result = {}
        for board in self.positions.values():
            if enemy_moved:
                for move in fow_moves(board):
                    board.push(move)
                    try:
                        if board.halfmove_clock < 100 and survived(board, not self.side) and evidence.matches(board):
                            result[key(board)] = board.copy(stack=False)
                    finally:
                        board.pop()
            elif board.halfmove_clock < 100 and (not self.own_pending or survived(board, self.side)) and evidence.matches(board):
                result[key(board)] = board
            if len(result) > self.capacity:
                raise BeliefLimit(f'Exact position set exceeds {self.capacity}; no approximation was substituted')
        if not result:
            raise RuntimeError('Exact belief became empty: inconsistent input or implementation error')
        self.positions = result
        self.peak = max(self.peak, len(result))
        self.started, self.own_pending = True, False
        self.seconds += time.perf_counter() - started

    def record_move(self, move):
        result = {}
        for board in self.positions.values():
            if move not in fow_moves(board):
                raise RuntimeError('One information set has inconsistent legal actions')
            child = board.copy(stack=False)
            child.push(move)
            result[key(child)] = child
        self.positions = result
        self.own_pending = True

    def sample(self, count, rng):
        boards = list(self.positions.values())
        return rng.sample(boards, min(count, len(boards)))

    def sample_unseen(self, count, rng, represented):
        boards = [b for k, b in self.positions.items() if k not in represented]
        return rng.sample(boards, min(count, len(boards)))
