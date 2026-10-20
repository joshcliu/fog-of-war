"""One-step common-action evaluation under hidden-state uncertainty.

One move is chosen across all hypotheses. This is a practical search baseline,
not CFR/KLUSS and not an equilibrium solver. Risk and fallback weights are
heuristics whose usefulness must be established with ablations.
"""
from __future__ import annotations
import math
import random
import time
import chess
from referee import FowBoard
from uniform_random import ObservationTracker, candidates
from belief import Belief

VALUES = {chess.PAWN: 1., chess.KNIGHT: 3.2, chess.BISHOP: 3.3,
          chess.ROOK: 5., chess.QUEEN: 9., chess.KING: 100.}


def positional(piece, square):
    f, r = chess.square_file(square), chess.square_rank(square)
    advance = r if piece.color else 7 - r
    center = 7 - abs(3.5-f) - abs(3.5-r)
    if piece.piece_type == chess.PAWN:
        return .06 * advance + .035 * center + .12 * max(0, advance-3)
    if piece.piece_type in (chess.KNIGHT, chess.BISHOP):
        return .08 * center + .10 * (advance > 0)
    if piece.piece_type == chess.KING:
        return -.07 * advance
    return .015 * center


def immediate(board, move, side):
    piece = board.piece_at(move.from_square)
    victim = board.piece_at(move.to_square)
    value = VALUES[victim.piece_type] if victim else 0.
    if board.is_en_passant(move):
        value += 1.
    if move.promotion:
        value += VALUES[move.promotion] - 1.
    value += positional(piece, move.to_square) - positional(piece, move.from_square)
    if board.is_castling(move):
        value += .4
    return value


def hidden_king_risk(board, view, side):
    """Geometric fallback: unseen first blockers may hide slider attacks."""
    king = board.king(side)
    if king is None:
        return 1.
    kf, kr = chess.square_file(king), chess.square_rank(king)
    risk = 0.
    for df, dr in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
        for distance in range(1, 8):
            f, r = kf + df*distance, kr + dr*distance
            if not (0 <= f < 8 and 0 <= r < 8):
                break
            square = chess.square(f, r)
            if board.piece_at(square):
                break
            if view[square] == '?':
                risk += .08 / math.sqrt(distance)
                break
    for square in chess.SquareSet(chess.BB_KNIGHT_ATTACKS[king]):
        if view[square] == '?':
            risk += .025
    return risk


class Agent:
    def __init__(self, side, seed=None, mode='belief', particles=256,
                 risk_weight=150., opponent_prior='capture'):
        self.side, self.mode, self.risk_weight = side, mode, risk_weight
        self.rng = random.Random(seed)
        self.tracker = ObservationTracker(side)
        self.belief = Belief(side, seed, particles, opponent_prior) if mode == 'belief' else None
        self.recent_moves = []
        self.last_metrics = {}

    def observe(self, view):
        self.tracker.observe(view)
        if self.belief:
            self.belief.observe(view)

    def choose(self):
        started = time.perf_counter()
        visible, moves = candidates(self.tracker.current, self.side,
                                    self.tracker.rights, self.tracker.previous)
        if not moves:
            return None
        if self.mode == 'random':
            return self.rng.choice(moves)
        self.rng.shuffle(moves)
        particles = self.belief.particles if self.belief else []
        scores = []
        for move in moves:
            after = visible.copy(stack=False)
            after.push(move)
            king = after.king(self.side)
            apparent_loss = king is None or after.is_attacked_by(not self.side, king)
            value = immediate(visible, move, self.side)
            # Conservative visible-board penalty: an unseen blocker could stop
            # a slider attack, so this is not a proof of loss in every hypothesis.
            value -= 1000. * apparent_loss
            moved = after.piece_at(move.to_square)
            if after.is_attacked_by(not self.side, move.to_square):
                defended = after.is_attacked_by(self.side, move.to_square)
                value -= VALUES[moved.piece_type] * (.25 if defended else .8)
            enemy_king = after.king(not self.side)
            if enemy_king is not None and after.is_attacked_by(self.side, enemy_king):
                value += 1.2  # A threat, not an immediate win.
            value -= .12 * self.recent_moves.count(move.uci())
            probability = 0.
            if particles:
                for p in particles:
                    full = p.board.copy(stack=False)
                    full.push(move)
                    k = full.king(self.side)
                    if k is None or full.is_attacked_by(not self.side, k):
                        probability += p.weight
                    elif full.is_attacked_by(not self.side, move.to_square):
                        value -= .35 * p.weight * VALUES[moved.piece_type]
                value -= self.risk_weight * probability
            elif self.belief:
                # Depletion is explicit. Memories are threat heuristics, not particles.
                for square, (piece, age) in self.belief.seen.items():
                    if self.tracker.current[square] != '?' or square == move.to_square:
                        continue
                    ghost = after.copy(stack=False)
                    if ghost.piece_at(square) is None:
                        ghost.set_piece_at(square, piece)
                        if king is not None and king in ghost.attacks(square):
                            value -= 8. * .65**age
                value -= 2. * hidden_king_risk(after, self.tracker.current, self.side)
            scores.append((value, move, probability))
        value, chosen, danger = max(scores, key=lambda row: row[0])
        self.last_metrics = {
            'particles': len(particles), 'depleted': bool(self.belief and not particles),
            'depletions': self.belief.depletions if self.belief else 0,
            'sampledKingRisk': round(danger, 5),
            'searchMs': round((time.perf_counter()-started)*1000, 3),
        }
        return chosen

    def record_move(self, move):
        self.tracker.record_move(move)
        if self.belief:
            self.belief.record_move(move)
        self.recent_moves.append(move.uci())
        self.recent_moves = self.recent_moves[-12:]
