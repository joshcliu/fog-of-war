"""Bounded observation-conditioned particles, plus explicit memory on depletion.

Particles approximate possible full positions, not a calibrated posterior. When
sampling loses every consistent position, we report depletion and use a separate
heuristic fallback; we never pretend an invented board is history-consistent.
"""
from __future__ import annotations
from dataclasses import dataclass
import random
import chess
from referee import FowBoard, fow_moves, observation


@dataclass
class Particle:
    board: FowBoard
    weight: float


class Evidence:
    def __init__(self, view, side):
        self.view, self.side = view, side
        self.known = sum(1 << s for s, c in enumerate(view) if c != '?')
        self.occupied = sum(1 << s for s, c in enumerate(view) if c not in '?-')
        self.pieces = {}
        for s, c in enumerate(view):
            if c not in '?-':
                p = chess.Piece.from_symbol(c)
                key = (p.piece_type, p.color)
                self.pieces[key] = self.pieces.get(key, 0) | (1 << s)
        self.ours = sum(mask for (kind, color), mask in self.pieces.items() if color == side)

    def matches(self, board):
        if board.occupied & self.known != self.occupied:
            return False
        if board.occupied_co[self.side] != self.ours:
            return False
        for (kind, color), mask in self.pieces.items():
            if board.pieces_mask(kind, color) & self.known != mask:
                return False
        # The entire visibility mask, not just visible pieces, is evidence.
        return observation(board, self.side) == self.view


def prior(board, move, kind):
    if kind == 'uniform':
        return 1.0
    target = board.piece_at(move.to_square)
    piece = board.piece_at(move.from_square)
    # Capture targets of legal FoW moves are visible to the moving player.
    values = [0, 1, 3, 3, 5, 9, 10]
    value = 1.0 + (values[target.piece_type] if target else 0)
    if board.is_en_passant(move):
        value += 1
    if move.promotion:
        value += 4
    if piece.piece_type in (chess.PAWN, chess.KNIGHT, chess.BISHOP):
        f, r = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        value += .15 * (7 - abs(3.5 - f) - abs(3.5 - r))
    return value


class Belief:
    def __init__(self, side, seed=None, capacity=256, opponent_prior='capture'):
        self.side = side
        self.rng = random.Random(seed)
        self.capacity = capacity
        self.opponent_prior = opponent_prior
        self.particles = [Particle(FowBoard(), 1.0)]
        self.started = False
        self.own_pending = False
        self.depletions = 0
        self.resamples = 0
        self.seen = {}  # square -> (piece, number of opponent moves since sighting)
        self.view = None

    def observe(self, view):
        enemy_moved = self.started and not self.own_pending
        if enemy_moved:
            self.seen = {s: (p, age + 1) for s, (p, age) in self.seen.items()}
        for s, char in enumerate(view):
            if char != '?':
                self.seen.pop(s, None)
                if char != '-':
                    piece = chess.Piece.from_symbol(char)
                    if piece.color != self.side:
                        self.seen[s] = (piece, 0)
        self.seen = {s: v for s, v in self.seen.items() if v[1] <= 6}
        evidence = Evidence(view, self.side)
        survivors = []
        had_particles = bool(self.particles)
        for particle in self.particles:
            board = particle.board
            if not enemy_moved:
                # Receiving another observation after our move proves survival.
                # This must not be applied after an enemy move: a new threat
                # then gives us one normal turn to escape.
                if self.own_pending:
                    king = board.king(self.side)
                    if king is None or board.is_attacked_by(not self.side, king):
                        continue
                if evidence.matches(board):
                    survivors.append(particle)
                continue
            moves = fow_moves(board)
            weights = [prior(board, move, self.opponent_prior) for move in moves]
            total = sum(weights)
            for move, w in zip(moves, weights):
                after = board.copy(stack=False)
                after.push(move)
                king = after.king(not self.side)
                # Observing the next ply tells us the enemy did not already lose.
                if king is None or after.king(self.side) is None:
                    continue
                if after.is_attacked_by(self.side, king):
                    continue
                if evidence.matches(after):
                    survivors.append(Particle(after, particle.weight * w / total))
        if had_particles and not survivors:
            self.depletions += 1
        self.particles = self._compress(survivors)
        self.started = True
        self.own_pending = False
        self.view = view

    def _compress(self, particles):
        combined = {}
        for particle in particles:
            # Include EP and rights; clocks are irrelevant to this one-step model.
            key = particle.board.fen(en_passant='fen').split()[:4]
            key = tuple(key)
            if key in combined:
                combined[key].weight += particle.weight
            else:
                combined[key] = Particle(particle.board, particle.weight)
        particles = list(combined.values())
        total = sum(p.weight for p in particles)
        if not total:
            return []
        for p in particles:
            p.weight /= total
        if len(particles) <= self.capacity:
            return particles
        self.resamples += 1
        # Systematic resampling: retained weights are multiplicities / capacity.
        self.rng.shuffle(particles)
        start = self.rng.random() / self.capacity
        result = {}
        index, cumulative = 0, particles[0].weight
        for j in range(self.capacity):
            point = start + j / self.capacity
            while point > cumulative and index < len(particles) - 1:
                index += 1
                cumulative += particles[index].weight
            if index not in result:
                result[index] = Particle(particles[index].board, 0.0)
            result[index].weight += 1.0 / self.capacity
        return list(result.values())

    def record_move(self, move):
        remaining = []
        for p in self.particles:
            if move in fow_moves(p.board):
                after = p.board.copy(stack=False)
                after.push(move)
                remaining.append(Particle(after, p.weight))
        self.particles = self._compress(remaining)
        self.seen.pop(move.to_square, None)
        self.own_pending = True
