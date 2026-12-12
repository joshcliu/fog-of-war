"""NumPy-only, opt-in execution of the explicit-inventory placement model.

This scores existing candidate placements. It does not create chess states,
certify histories, select roots, or modify a playing policy.
"""
import time
import numpy as np
from .belief_runtime import InventoryMasks, check
from .belief_runtime_v2 import PlacementScorer as Parent


class BudgetFeatures:
    """Private capacities including the current square, plus earlier tokens."""
    def __init__(self, masks):
        self.masks = masks
        square = np.arange(64)
        color = (square // 8 + square % 8) % 2
        eligible = np.stack(((square // 8 > 0) & (square // 8 < 7), color == 0, color == 1), -1)
        unions = (eligible[:, None] & masks.subsets.astype(bool)[None]).any(-1)
        available = masks.hidden & masks.enemy
        mandatory = masks.hidden & ~masks.empty
        self.capacity = masks.capacity + (available[:, None] & unions)
        self.mandatory_capacity = masks.mandatory_capacity + (mandatory[:, None] & unions)
        self.required = masks.required + mandatory

    def before(self, index, counts):
        if not 0 <= index < 64 or counts.ndim != 2 or counts.shape[1] != 7 or not np.issubdtype(counts.dtype, np.integer):
            raise ValueError('Expected current square and integral B,7 prefix counts')
        m = self.masks
        combined = m.base + counts
        n = len(counts)
        return np.concatenate((
            np.maximum(m.lower - combined, 0).astype(np.float32) / 16,
            (m.upper - combined).astype(np.float32) / 16,
            (m.remaining - counts.sum(-1))[:, None].astype(np.float32) / 16,
            np.broadcast_to(self.capacity[index], (n, 7)).astype(np.float32) / 64,
            np.broadcast_to(self.mandatory_capacity[index], (n, 7)).astype(np.float32) / 64,
            np.full((n, 1), self.required[index], dtype=np.float32) / 64), -1)


class PlacementScorer(Parent):
    shapes = dict(Parent.shapes, **{'budget_projection.weight': (96, 30)})

    def score(self, tokens, facts, *, use_budget=False, deadline=None, clock=time.monotonic):
        if not use_budget:
            return super().score(tokens, facts, deadline=deadline, clock=clock)
        check(deadline, clock)
        if self.features is None or facts.ply != self.events - 1:
            raise ValueError('Private history and inventory endpoint disagree')
        constraints = InventoryMasks(self.features, facts)
        masks = constraints.masks(tokens, deadline=deadline, clock=clock)
        tokens = np.asarray(tokens)
        if not len(tokens):
            raise ValueError('Need at least one candidate placement')
        budget = BudgetFeatures(constraints)
        w = self.weights
        h = np.repeat(self.hidden, len(tokens), axis=0)
        previous = np.full(len(tokens), 7, dtype=np.int64)
        counts = np.zeros((len(tokens), 7), dtype=np.int64)
        total = np.zeros(len(tokens), dtype=np.float64)
        rows = np.arange(len(tokens))
        for index in range(64):
            check(deadline, clock)
            fixed = np.concatenate((self.hidden[0], self.spatial[index], w['square.weight'][index]))
            joined = np.concatenate((np.broadcast_to(fixed, (len(tokens), 88)), w['token.weight'][previous]), axis=1)
            joined = joined + np.dot(budget.before(index, counts), w['budget_projection.weight'].T)
            if not np.isfinite(joined).all():
                raise FloatingPointError('Nonfinite budget projection')
            h = self._gru(joined, h, 'decoder', '_l0')
            raw = np.where(masks[:, index], self.linear(h, 'output'), -np.inf)
            logs = raw - np.logaddexp.reduce(raw, axis=1)[:, None]
            total += logs[rows, tokens[:, index]]
            counts[rows, constraints.indices[index, tokens[:, index]]] += (tokens[:, index] > 0) & constraints.hidden[index]
            previous = tokens[:, index]
        check(deadline, clock)
        if not np.isfinite(total).all():
            raise FloatingPointError('Nonfinite placement score')
        return total
