"""Online hidden-reply forecasts from the observer's own transitions only."""
from collections import defaultdict
from functools import lru_cache

import numpy as np

PIECES = "pnbrqk"
EVENTS = 15  # same, six own losses, six enemy appearances, disappearance, other


def context(before, black_to_move, ply):
    enemy = PIECES if black_to_move else PIECES.upper()
    visible = 64 - before.count("?")
    major_minor_king = sum(before.count(piece) for piece in enemy[1:])
    return (int(black_to_move), sum(ply >= t for t in (12, 32, 64)),
            sum(visible >= t for t in (24, 36)), min(major_minor_king, 2))


def event(before, after, black_to_move):
    if before == after:
        return 0
    enemy = PIECES if black_to_move else PIECES.upper()
    own = enemy.swapcase()
    for i, piece in enumerate(own):
        if before.count(piece) > after.count(piece):
            return 1 + i
    for i, piece in enumerate(enemy):
        if any(new == piece and old != new for old, new in zip(before, after)):
            return 7 + i
    if any(old in enemy and old != new for old, new in zip(before, after)):
        return 13
    return 14


def levels(key):
    return ((), key[:2], key)


def normalize(rows):
    return rows / rows.sum(axis=-1, keepdims=True)


class Head:
    def __init__(self, categories, style_count):
        self.size = categories
        self.counts = defaultdict(lambda: np.zeros((style_count, categories), dtype=int))

    def record(self, key, style, label):
        for level in levels(key):
            self.counts[level][style, label] += 1

    @lru_cache(maxsize=None)
    def probabilities(self, key):
        base = np.ones(self.size) / self.size
        residual = np.ones(self.counts[()].shape)
        for level in levels(key):
            table = self.counts[level]
            pooled = normalize(table.sum(axis=0) + (1 if level == () else 48 * base))
            per_style = normalize(table + 64 * normalize(pooled * residual))
            residual = per_style / pooled
            base = pooled
        return base, per_style


class Observer:
    """A fresh observer for one side per game. Opponent identities never enter observe()."""
    def __init__(self, events, moves):
        self.events = events
        self.moves = moves
        self.log_prior = np.zeros(events.counts[()].shape[0])

    def observe(self, before, after, black_to_move, ply, score):
        key = context(before, black_to_move, ply)
        result = event(before, after, black_to_move)
        likelihood = self.events.probabilities(key)[1][:, result] ** 0.5
        forecast = None
        if score and result == 0:
            pooled, heads = self.moves.probabilities(key)
            old = np.exp(self.log_prior - self.log_prior.max())
            weights = normalize(old * likelihood)
            fixed = normalize(likelihood)
            forecast = (pooled, fixed @ heads, weights @ heads, weights)
        self.log_prior += np.log(likelihood)
        return forecast
