"""Opt-in whole-board private context for autoregressive belief prediction.

Only encoded private observations/history enter attention. Candidate or teacher
tokens are consumed later by the unchanged decoder and inventory mechanism.
This is not a playing policy or a certificate of full-history reachability.
"""
import math
import torch
from torch import nn
from .budget_belief import BudgetBelief


class SpatialBelief(BudgetBelief):
    def __init__(self, memory_size=64, *, attention_enabled=False):
        super().__init__(memory_size)
        if type(attention_enabled) is not bool:
            raise ValueError('attention_enabled must be an explicit boolean')
        self.attention_enabled = attention_enabled
        self.context_heads = 2
        self.context_width = 32
        self.context_query = nn.Linear(memory_size + 24, self.context_width, bias=False)
        self.context_key = nn.Linear(24, self.context_width, bias=False)
        self.context_value = nn.Linear(24, self.context_width, bias=False)
        self.context_output = nn.Linear(self.context_width, 16, bias=False)

    def _contexts(self, hidden, spatial):
        base = super()._contexts(hidden, spatial)
        if not self.attention_enabled:
            return base
        n = len(hidden)
        depth = self.context_width // self.context_heads
        private = base[:, :, self.memory_size:]
        def heads(value):
            return value.reshape(n, 64, self.context_heads, depth).transpose(1, 2)
        query = heads(self.context_query(base))
        key = heads(self.context_key(private))
        value = heads(self.context_value(private))
        logits = torch.matmul(query, key.transpose(-1, -2)) / math.sqrt(depth)
        probabilities = torch.softmax(logits, dim=-1)
        attended = torch.matmul(probabilities, value).transpose(1, 2).reshape(n, 64, self.context_width)
        enriched = spatial + self.context_output(attended)
        result = torch.cat((base[:, :, :self.memory_size], enriched, base[:, :, -8:]), dim=-1)
        if not torch.isfinite(result).all():
            raise FloatingPointError('Nonfinite private spatial context')
        return result
