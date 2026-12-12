"""Portable raw-model density for supplied placements; no generation or bot hook.

The raw model was trained with count/king/visibility masks, not typed-inventory
masks. Substituting stricter masks here would change its likelihoods. Candidate
history/inventory validity remains a separate requirement of the root provider.
"""
import time
import numpy as np
from .belief_runtime import InventoryMasks, check
from .belief_runtime_v2 import PlacementScorer as Parent


class RawMasks(InventoryMasks):
    def allowed(self, index, counts):
        classes = np.arange(7)
        if not self.hidden[index]:
            return np.broadcast_to(classes == self.known[index], (len(counts), 7)).copy()
        remaining = self.remaining - counts.sum(-1)[:, None] - (classes > 0)
        kings = self.kings - counts[:, 6, None] - (classes == 6)
        result = ((remaining >= 0) & (kings >= 0) & (remaining >= kings)
                  & (remaining <= self.slots[index]) & (remaining >= self.required[index])
                  & np.where(classes == 0, self.empty[index], self.enemy[index]))
        if index // 8 in (0, 7):
            result[:, 1] = False
        return result


class PlacementScorer(Parent):
    def score(self, tokens, facts, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        if self.features is None or facts.ply != self.events - 1:
            raise ValueError('Private history and placement endpoint disagree')
        masks = RawMasks(self.features, facts).masks(tokens, deadline=deadline, clock=clock)
        tokens = np.asarray(tokens)
        if not len(tokens):
            raise ValueError('Need at least one supplied placement')
        w = self.weights
        hidden = np.repeat(self.hidden, len(tokens), axis=0)
        previous = np.full(len(tokens), 7, dtype=np.int64)
        total = np.zeros(len(tokens), dtype=np.float64)
        rows = np.arange(len(tokens))
        for square in range(64):
            check(deadline, clock)
            fixed = np.concatenate((self.hidden[0], self.spatial[square], w['square.weight'][square]))
            joined = np.concatenate((np.broadcast_to(fixed, (len(tokens), 88)), w['token.weight'][previous]), axis=1)
            hidden = self._gru(joined, hidden, 'decoder', '_l0')
            raw = np.where(masks[:, square], self.linear(hidden, 'output'), -np.inf)
            logs = raw - np.logaddexp.reduce(raw, axis=1)[:, None]
            total += logs[rows, tokens[:, square]]
            previous = tokens[:, square]
        check(deadline, clock)
        if not np.isfinite(total).all():
            raise FloatingPointError('Nonfinite raw placement score')
        return total
