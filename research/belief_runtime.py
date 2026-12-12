"""NumPy execution of JointBelief for scoring candidate enemy placements.

This module neither creates worlds nor certifies their history. The caller must
retain the enumerator's state/rights and verify its snapshot before using scores.
Scores describe placements, not posterior probabilities of full chess states.
There is deliberately no bot hook, root sampler or policy mixture here.
"""
from dataclasses import dataclass
import time

import numpy as np


class ScoringDeadline(TimeoutError):
    pass


def check(deadline, clock):
    if deadline is not None and clock() >= deadline:
        raise ScoringDeadline('No completed belief operation before deadline')


@dataclass(frozen=True)
class PrivateInventory:
    side: bool
    ply: int
    enemy_total: int
    captures: tuple

    @property
    def enemy_moves(self):
        return self.ply // 2 if self.side else (self.ply + 1) // 2


def private_features(value):
    x = np.asarray(value, dtype=np.float32)
    if x.shape != (23, 8, 8) or not np.isfinite(x).all() or not ((x == 0) | (x == 1)).all():
        raise ValueError('Expected finite binary canonical private planes')
    f = x.reshape(23, 64)
    if (f[:12].sum(0) > 1).any() or f[5].sum() != 1:
        raise ValueError('Overlapping pieces or missing own king')
    if (f[:12].sum(0)[f[12] == 0] != 0).any():
        raise ValueError('A hidden square contains supplied information')
    return x.copy()


class InventoryMasks:
    """Necessary private/prefix constraints, independent of Torch execution."""
    subsets = np.asarray(((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0),
                          (1, 0, 1), (0, 1, 1), (1, 1, 1)), dtype=np.int64)

    def __init__(self, features, facts):
        flat = private_features(features).reshape(23, 64)
        if (type(facts.side) is not bool or type(facts.ply) is not int or facts.ply < 0
                or type(facts.enemy_total) is not int or not 1 <= facts.enemy_total <= 16
                or len(facts.captures) + facts.enemy_total != 16):
            raise ValueError('Invalid private capture ledger')
        self.hidden = flat[12] == 0
        enemy = flat[6:12]
        self.known = np.where(enemy.sum(0) > 0, enemy.argmax(0) + 1, 0)
        self.known[self.hidden] = -1
        self.remaining = facts.enemy_total - int((self.known > 0).sum())
        self.kings = 1 - int((self.known == 6).sum())
        if not 0 <= self.kings <= self.remaining <= self.hidden.sum():
            raise ValueError('Visible inventory contradicts captures')
        if (self.known[np.r_[0:8, 56:64]] == 1).any():
            raise ValueError('Unpromoted pawn on back rank')
        self.empty = np.ones(64, dtype=bool)
        self.enemy = np.ones(64, dtype=bool)
        for square in np.flatnonzero(flat[0]):
            rank, file = divmod(int(square), 8)
            if rank == 7:
                raise ValueError('Own unpromoted pawn on final rank')
            forward = square + 8
            if self.hidden[forward]:
                self.empty[forward] = False
            if rank == 1 and self.known[forward] == 0 and flat[:6, forward].sum() == 0:
                if self.hidden[square + 16]:
                    self.empty[square + 16] = False
            for offset in (-1, 1):
                if 0 <= file + offset < 8 and self.hidden[forward + offset]:
                    self.enemy[forward + offset] = False
        if not (self.empty | self.enemy).all():
            raise ValueError('Private pawn visibility is contradictory')
        available = self.hidden & self.enemy
        mandatory = self.hidden & ~self.empty
        if not mandatory.sum() <= self.remaining <= available.sum():
            raise ValueError('Private occupancy contradicts inventory')

        def suffix(value):
            return np.cumsum(value[::-1], axis=0)[::-1] - value

        self.slots = suffix(available.astype(np.int64))
        self.required = suffix(mandatory.astype(np.int64))
        square = np.arange(64)
        color = (square % 8 + square // 8) % 2
        self.indices = np.column_stack((np.zeros(64, int), np.zeros(64, int),
            np.ones(64, int), 2 + color, np.full(64, 4), np.full(64, 5), np.full(64, 6)))
        self.base = np.zeros(7, dtype=np.int64)
        for piece, actual_color in facts.captures:
            if len(piece) != 1 or piece not in 'pnbrqk' or actual_color not in (0, 1) or piece == 'k':
                raise ValueError('Invalid nonterminal capture ledger')
            category = (2 + (actual_color ^ int(not facts.side)) if piece == 'b'
                        else {'p': 0, 'n': 1, 'r': 4, 'q': 5}[piece])
            self.base[category] += 1
        for square in np.flatnonzero(self.known > 0):
            self.base[self.indices[square, self.known[square]]] += 1
        self.lower = np.asarray([max(0, 8 - facts.enemy_moves // 5), 2, 1, 1, 2, 1, 1])
        self.upper = np.asarray([8, 16, 16, 16, 16, 16, 1])
        square = np.arange(64)
        accepts = np.stack(((square // 8 > 0) & (square // 8 < 7), color == 0, color == 1), -1)
        unions = (accepts[:, None] & self.subsets.astype(bool)[None]).any(-1)
        self.capacity = suffix((available[:, None] & unions).astype(np.int64))
        self.mandatory_capacity = suffix((mandatory[:, None] & unions).astype(np.int64))

    def allowed(self, index, counts):
        classes = np.arange(7)
        after = counts[:, None] + (classes > 0)[None, :, None] * int(self.hidden[index]) * np.eye(7, dtype=np.int64)[self.indices[index]][None]
        combined = self.base[None, None] + after
        need = np.maximum(self.lower[None, None] - combined, 0)
        remaining = self.remaining - after.sum(-1)
        demands = need[..., [0, 2, 3]] @ self.subsets.T
        outside = np.maximum(demands - self.mandatory_capacity[index], 0).max(-1)
        feasible = ((demands <= self.capacity[index]).all(-1)
                    & (need.sum(-1) <= remaining)
                    & (remaining >= self.required[index])
                    & (remaining <= self.capacity[index, -1])
                    & (outside <= remaining - self.required[index]))
        if self.hidden[index]:
            r = self.remaining - counts.sum(-1)[:, None] - (classes > 0)
            k = self.kings - counts[:, 6, None] - (classes == 6)
            parent = ((r >= 0) & (k >= 0) & (r >= k) & (r <= self.slots[index])
                      & (r >= self.required[index])
                      & np.where(classes == 0, self.empty[index], self.enemy[index]))
            if index // 8 in (0, 7):
                parent[:, 1] = False
        else:
            parent = np.broadcast_to(classes == self.known[index], (len(counts), 7))
        return parent & feasible & (combined <= self.upper).all(-1)

    def masks(self, tokens, *, deadline=None, clock=time.monotonic):
        values = np.asarray(tokens)
        if values.ndim != 2 or values.shape[1] != 64 or not np.issubdtype(values.dtype, np.integer) or not ((values >= 0) & (values <= 6)).all():
            raise ValueError('Expected integral candidate placement tokens B,64')
        counts = np.zeros((len(values), 7), dtype=np.int64)
        result = np.empty((len(values), 64, 7), dtype=bool)
        for index in range(64):
            check(deadline, clock)
            result[:, index] = self.allowed(index, counts)
            if not result[np.arange(len(values)), index, values[:, index]].all():
                raise ValueError('Candidate placement violates private inventory')
            occupied = (values[:, index] > 0) & self.hidden[index]
            counts[np.arange(len(values)), self.indices[index, values[:, index]]] += occupied
        return result


class PlacementScorer:
    """Incremental private encoder; interrupted operations never commit partially."""
    shapes = {
        'encoder.0.weight': (16, 32, 3, 3), 'encoder.0.bias': (16,),
        'encoder.2.weight': (16, 16, 3, 3), 'encoder.2.bias': (16,),
        'summary.1.weight': (64, 1024), 'summary.1.bias': (64,),
        'memory.weight_ih': (192, 64), 'memory.weight_hh': (192, 64),
        'memory.bias_ih': (192,), 'memory.bias_hh': (192,),
        'square.weight': (64, 8), 'token.weight': (8, 8),
        'decoder.weight_ih_l0': (192, 96), 'decoder.weight_hh_l0': (192, 64),
        'decoder.bias_ih_l0': (192,), 'decoder.bias_hh_l0': (192,),
        'output.weight': (7, 64), 'output.bias': (7,)}

    def __init__(self, weights):
        if set(weights) != set(self.shapes):
            raise ValueError('Unexpected checkpoint parameter names')
        self.weights = {}
        for name, shape in self.shapes.items():
            value = np.asarray(weights[name], dtype=np.float32)
            if value.shape != shape or not np.isfinite(value).all():
                raise ValueError('Invalid checkpoint tensor: ' + name)
            self.weights[name] = value.copy()
        self.reset()

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as raw:
            return cls({name: raw[name] for name in raw.files})

    def reset(self):
        self.hidden = np.zeros((1, 64), dtype=np.float32)
        self.last = np.full((8, 8), 7, dtype=np.int64)
        self.age = np.full((8, 8), 64, dtype=np.float32)
        self.features = self.spatial = None
        self.events = 0

    def _gru(self, x, h, prefix, suffix=''):
        w = self.weights
        a = x @ w[prefix + '.weight_ih' + suffix].T + w[prefix + '.bias_ih' + suffix]
        b = h @ w[prefix + '.weight_hh' + suffix].T + w[prefix + '.bias_hh' + suffix]
        ar, az, an = np.split(a, 3, axis=-1)
        br, bz, bn = np.split(b, 3, axis=-1)
        def sigmoid(v):
            return np.exp(-np.logaddexp(np.float32(0), -v))
        reset, retain = sigmoid(ar + br), sigmoid(az + bz)
        new = np.tanh(an + reset * bn)
        return (1 - retain) * new + retain * h

    def observe(self, feature, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        feature = private_features(feature)
        visible = feature[12] > 0
        enemy = feature[6:12]
        observed = np.where(enemy.sum(0) > 0, enemy.argmax(0) + 1, 0)
        last = np.where(visible, observed, self.last)
        age = np.where(visible, 0, np.minimum(self.age + 1, 64)).astype(np.float32)
        extra = np.concatenate((np.eye(8, dtype=np.float32)[last].transpose(2, 0, 1), age[None] / 64))
        x = np.concatenate((feature, extra))
        w = self.weights
        for name in ('encoder.0', 'encoder.2'):
            check(deadline, clock)
            windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, ((0, 0), (1, 1), (1, 1))), (3, 3), axis=(1, 2))
            patches = windows.transpose(1, 2, 0, 3, 4).reshape(64, -1)
            x = np.maximum(patches @ w[name + '.weight'].reshape(16, -1).T + w[name + '.bias'], 0).T.reshape(16, 8, 8)
        summary = np.tanh(x.reshape(1, -1) @ w['summary.1.weight'].T + w['summary.1.bias'])
        hidden = self._gru(summary, self.hidden, 'memory')
        check(deadline, clock)
        self.hidden, self.last, self.age = hidden, last, age
        self.spatial, self.features = x.reshape(16, 64).T.copy(), feature
        self.events += 1

    def score(self, tokens, facts, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        if self.features is None or facts.ply != self.events - 1:
            raise ValueError('Private history and inventory endpoint disagree')
        masks = InventoryMasks(self.features, facts).masks(tokens, deadline=deadline, clock=clock)
        tokens = np.asarray(tokens)
        if not len(tokens):
            raise ValueError('Need at least one candidate placement')
        w = self.weights
        h = np.repeat(self.hidden, len(tokens), axis=0)
        previous = np.full(len(tokens), 7, dtype=np.int64)
        total = np.zeros(len(tokens), dtype=np.float64)
        for index in range(64):
            check(deadline, clock)
            fixed = np.concatenate((self.hidden[0], self.spatial[index], w['square.weight'][index]))
            joined = np.concatenate((np.broadcast_to(fixed, (len(tokens), 88)), w['token.weight'][previous]), axis=1)
            h = self._gru(joined, h, 'decoder', '_l0')
            raw = h @ w['output.weight'].T + w['output.bias']
            raw = np.where(masks[:, index], raw, -np.inf)
            logs = raw - np.logaddexp.reduce(raw, axis=1)[:, None]
            total += logs[np.arange(len(tokens)), tokens[:, index]]
            previous = tokens[:, index]
        check(deadline, clock)
        if not np.isfinite(total).all():
            raise ValueError('Nonfinite placement score')
        return total
