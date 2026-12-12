"""Portable private-only spatial attention for existing placement scores.

No root selection or bot hooks. Disabled attention preserves the qualified
budget runtime exactly; enabled attention enriches a temporary scoring view.
"""
from copy import copy
import math
import time
import numpy as np
from .belief_runtime import check
from .belief_runtime_budget import PlacementScorer as Parent


class PlacementScorer(Parent):
    shapes = dict(Parent.shapes, **{
        'context_query.weight': (32, 88),
        'context_key.weight': (32, 24),
        'context_value.weight': (32, 24),
        'context_output.weight': (16, 32),
    })

    def __init__(self, weights, *, attention_enabled=False):
        if type(attention_enabled) is not bool:
            raise ValueError('attention_enabled must be an explicit boolean')
        super().__init__(weights)
        self.attention_enabled = attention_enabled

    @classmethod
    def load(cls, path, *, attention_enabled=False):
        with np.load(path, allow_pickle=False) as archive:
            weights = {name: archive[name] for name in archive.files}
        return cls(weights, attention_enabled=attention_enabled)

    def enriched_spatial(self, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        if self.features is None:
            raise ValueError('No private history endpoint')
        w = self.weights
        private = np.concatenate((self.spatial, w['square.weight']), axis=-1)
        context = np.concatenate((np.broadcast_to(self.hidden, (64, 64)), private), axis=-1)
        projections = []
        for name, value in (('query', context), ('key', private), ('value', private)):
            check(deadline, clock)
            projected = np.dot(value, w['context_'+name+'.weight'].T)
            if not np.isfinite(projected).all():
                raise FloatingPointError('Nonfinite private attention '+name)
            projections.append(projected.reshape(64, 2, 16).transpose(1, 0, 2))
        query, key, value = projections
        heads = []
        for head in range(2):
            check(deadline, clock)
            logits = np.dot(query[head], key[head].T) / np.float32(math.sqrt(16))
            if not np.isfinite(logits).all():
                raise FloatingPointError('Nonfinite attention logits')
            mass = np.exp(logits-logits.max(axis=-1, keepdims=True))
            probability = mass/mass.sum(axis=-1, keepdims=True)
            heads.append(np.dot(probability, value[head]))
        attended = np.stack(heads).transpose(1, 0, 2).reshape(64, 32)
        result = self.spatial + np.dot(attended, w['context_output.weight'].T)
        if not np.isfinite(result).all():
            raise FloatingPointError('Nonfinite enriched spatial context')
        check(deadline, clock)
        return result

    def score(self, tokens, facts, *, use_budget=False, deadline=None, clock=time.monotonic):
        if not self.attention_enabled:
            return super().score(tokens, facts, use_budget=use_budget, deadline=deadline, clock=clock)
        check(deadline, clock)
        if self.features is None or facts.ply != self.events-1:
            raise ValueError('Private history and inventory endpoint disagree')
        # Parent scoring is read-only. A private view avoids mutating the actual
        # endpoint, including when scoring or context construction is interrupted.
        view = copy(self)
        view.spatial = self.enriched_spatial(deadline=deadline, clock=clock)
        return Parent.score(view, tokens, facts, use_budget=use_budget, deadline=deadline, clock=clock)
