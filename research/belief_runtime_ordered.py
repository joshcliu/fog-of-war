"""Portable ordered placement likelihoods, without a playing-bot hook.

Only the decoding sequence changes; physical square features stay canonical.
The scorer evaluates supplied placements and never certifies full histories.
The inherited default remains the previous, single-order scorer.
"""
import time
import numpy as np
from .belief_runtime import InventoryMasks, check
from .belief_runtime_budget import PlacementScorer as Parent, BudgetFeatures

FORWARD = tuple(range(64))
REVERSE = tuple(reversed(FORWARD))


class OrderedMasks(InventoryMasks):
    """Store ordered suffix capacities at their physical square indices."""
    def __init__(self, features, facts, order):
        if (not isinstance(order, (list, tuple)) or len(order) != 64
                or any(type(i) is not int for i in order) or sorted(order) != list(FORWARD)):
            raise ValueError('Expected explicit permutation of 64 canonical squares')
        super().__init__(features, facts)
        self.order = tuple(order)
        sequence = np.asarray(order)
        square = np.arange(64)
        color = (square // 8 + square % 8) % 2
        accepts = np.stack(((square // 8 > 0) & (square // 8 < 7), color == 0, color == 1), -1)
        unions = (accepts[:, None] & self.subsets.astype(bool)[None]).any(-1)
        available = self.hidden & self.enemy
        mandatory = self.hidden & ~self.empty

        def suffix(values):
            ordered = values[sequence].astype(np.int64)
            result = np.empty_like(ordered)
            result[sequence] = np.cumsum(ordered[::-1], axis=0)[::-1] - ordered
            return result

        self.slots = suffix(available)
        self.required = suffix(mandatory)
        self.capacity = suffix(available[:, None] & unions)
        self.mandatory_capacity = suffix(mandatory[:, None] & unions)

    def masks(self, tokens, *, deadline=None, clock=time.monotonic):
        values = np.asarray(tokens)
        if (values.ndim != 2 or values.shape[1] != 64
                or not np.issubdtype(values.dtype, np.integer)
                or not ((values >= 0) & (values <= 6)).all()):
            raise ValueError('Expected integral candidate placements B,64')
        counts = np.zeros((len(values), 7), dtype=np.int64)
        result = np.empty((len(values), 64, 7), dtype=bool)
        rows = np.arange(len(values))
        for square in self.order:
            check(deadline, clock)
            result[:, square] = self.allowed(square, counts)
            if not result[rows, square, values[:, square]].all():
                raise ValueError('Candidate violates private ordered inventory')
            occupied = (values[:, square] > 0) & self.hidden[square]
            counts[rows, self.indices[square, values[:, square]]] += occupied
        check(deadline, clock)
        return result


class PlacementScorer(Parent):
    def score_ordered(self, tokens, facts, *, order, use_budget=True,
                      deadline=None, clock=time.monotonic):
        check(deadline, clock)
        if self.features is None or facts.ply != self.events - 1:
            raise ValueError('Private history and inventory endpoint disagree')
        constraints = OrderedMasks(self.features, facts, order)
        masks = constraints.masks(tokens, deadline=deadline, clock=clock)
        tokens = np.asarray(tokens)
        if not len(tokens):
            raise ValueError('Need at least one candidate placement')
        budget = BudgetFeatures(constraints)
        w = self.weights
        hidden = np.repeat(self.hidden, len(tokens), axis=0)
        previous = np.full(len(tokens), 7, dtype=np.int64)
        counts = np.zeros((len(tokens), 7), dtype=np.int64)
        total = np.zeros(len(tokens), dtype=np.float64)
        rows = np.arange(len(tokens))
        for square in constraints.order:
            check(deadline, clock)
            fixed = np.concatenate((self.hidden[0], self.spatial[square], w['square.weight'][square]))
            inputs = np.concatenate((np.broadcast_to(fixed, (len(tokens), 88)), w['token.weight'][previous]), axis=1)
            if use_budget:
                inputs = inputs + np.dot(budget.before(square, counts), w['budget_projection.weight'].T)
            if not np.isfinite(inputs).all():
                raise FloatingPointError('Nonfinite ordered decoder input')
            hidden = self._gru(inputs, hidden, 'decoder', '_l0')
            raw = np.where(masks[:, square], self.linear(hidden, 'output'), -np.inf)
            logs = raw - np.logaddexp.reduce(raw, axis=1)[:, None]
            total += logs[rows, tokens[:, square]]
            counts[rows, constraints.indices[square, tokens[:, square]]] += (tokens[:, square] > 0) & constraints.hidden[square]
            previous = tokens[:, square]
        check(deadline, clock)
        if not np.isfinite(total).all():
            raise FloatingPointError('Nonfinite ordered placement score')
        return total

    def score_mixture(self, tokens, facts, *, deadline=None, clock=time.monotonic):
        forward = self.score_ordered(tokens, facts, order=FORWARD, deadline=deadline, clock=clock)
        reverse = self.score_ordered(tokens, facts, order=REVERSE, deadline=deadline, clock=clock)
        result = np.logaddexp(forward, reverse) - np.log(2.)
        check(deadline, clock)
        return result
