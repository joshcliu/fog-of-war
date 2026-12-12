"""Opt-in explicit inventory budgets for joint placement prediction.

The mask already knows how many pieces remain. This model exposes those same
private facts, together with earlier generated tokens, to the decoder logits.
It never sees future hidden labels. Physical masks and their support are unchanged.
These are placement proposals, not complete-history-compatible chess states.
"""
import time

import torch
from torch import nn

from .inventory_decoder import SUBSETS, check_deadline, sample as inventory_sample
from .inventory_feasibility import analyze_placement
from .joint_belief import JointBelief

BUDGET_FEATURES = 30


class BudgetInputs:
    """Thirty normalized values immediately BEFORE the current square.

    Categories: P,N,B0,B1,R,Q,K. The first fourteen entries are still-required
    and still-permitted piece counts, followed by remaining hidden units.
    Next come seven Hall-subset capacities, seven mandatory capacities, and
    the number of mandatory slots. Capacities include the current square.
    All slot facts come from the present private observation, not hidden labels.
    """
    def __init__(self, constraints):
        self.constraints = constraints
        device = constraints.base.device
        square = torch.arange(64, device=device)
        color = (square % 8 + square // 8) % 2
        eligible = torch.stack(((square//8 > 0) & (square//8 < 7), color == 0, color == 1), -1)
        subsets = torch.tensor(SUBSETS, dtype=torch.bool, device=device)
        unions = (eligible[:, None] & subsets[None]).any(-1)
        available = constraints.parent.hidden & constraints.parent.can_enemy
        mandatory = constraints.parent.hidden & ~constraints.parent.can_empty
        self.capacity = constraints.capacity + (available[:, :, None] & unions[None]).long()
        self.mandatory_capacity = constraints.mandatory_capacity + (mandatory[:, :, None] & unions[None]).long()
        self.mandatory = constraints.mandatory + mandatory.long()

    def _combine(self, counts, base, lower, upper, total, capacity, mandatory_capacity, mandatory):
        combined = base + counts
        return torch.cat(((lower-combined).clamp_min(0).float()/16,
                          (upper-combined).float()/16,
                          (total-counts.sum(-1))[..., None].float()/16,
                          capacity.float()/64, mandatory_capacity.float()/64,
                          mandatory[..., None].float()/64), -1)

    def before(self, index, counts):
        """Generation path. Counts include only already generated hidden pieces."""
        c = self.constraints
        if not 0 <= index < 64 or counts.shape != c.base.shape or counts.dtype != torch.long:
            raise ValueError('Expected current square and B,7 integral prefix counts')
        return self._combine(counts, c.base, c.lower, c.upper, c.parent.hidden_total,
                             self.capacity[:, index], self.mandatory_capacity[:, index],
                             self.mandatory[:, index])

    def teacher(self, targets):
        """Scoring/training path. No label at or after i enters feature i."""
        c = self.constraints
        if targets.shape != c.parent.known.shape or targets.dtype != torch.long or not ((targets >= 0) & (targets < 7)).all():
            raise ValueError('Expected B,64 placement tokens')
        indices = c.indices[torch.arange(64, device=targets.device)[None], targets]
        delta = torch.nn.functional.one_hot(indices, 7) * ((targets > 0) & c.parent.hidden)[:, :, None]
        counts = delta.cumsum(1) - delta
        return self._combine(counts, c.base[:, None], c.lower[:, None], c.upper,
                             c.parent.hidden_total[:, None], self.capacity,
                             self.mandatory_capacity, self.mandatory)


class BudgetBelief(JointBelief):
    def __init__(self, memory_size=64):
        super().__init__(memory_size)
        # Preserve the core decoder shapes and inherited initialization. A
        # paired no-budget control has exactly this architecture and weights.
        self.budget_projection = nn.Linear(BUDGET_FEATURES, self.decoder.input_size, bias=False)

    def teacher_logits(self, hidden, spatial, targets, *, constraints=None,
                       use_budget=False, conditioned=True):
        if not use_budget:
            return super().teacher_logits(hidden, spatial, targets, conditioned=conditioned)
        if constraints is None:
            raise ValueError('Budget features require private inventory constraints')
        context = self._contexts(hidden, spatial)
        features = BudgetInputs(constraints).teacher(targets)
        if features.shape[:2] != context.shape[:2]:
            raise ValueError('Constraint/context batch mismatch')
        previous = torch.full_like(targets, 7)
        if conditioned:
            previous[:, 1:] = targets[:, :-1]
        inputs = torch.cat((context, self.token(previous)), -1)
        encoded, _ = self.decoder(inputs + self.budget_projection(features.to(inputs.dtype)), hidden[None])
        return self.output(encoded)

    def log_prob(self, hidden, spatial, targets, constraints, *, use_budget=False, conditioned=True):
        masks = constraints.masks(targets)
        raw = self.teacher_logits(hidden, spatial, targets, constraints=constraints,
                                  use_budget=use_budget, conditioned=conditioned)
        return raw.masked_fill(~masks, -torch.inf).log_softmax(-1).gather(2, targets[:, :, None]).squeeze(-1).sum(1)

    @torch.no_grad()
    def sample(self, hidden, spatial, constraints, *, use_budget=False, conditioned=True,
               generator=None, deadline=None, clock=time.monotonic):
        """Generate complete proposals only; no target/board inputs are accepted.

        `conditioned` controls the previous-token embedding, while `use_budget`
        independently enables prefix-count features. Paired budget ablations
        keep `conditioned=True` on both arms.
        """
        if not use_budget:
            return inventory_sample(self, hidden, spatial, constraints, conditioned=conditioned,
                                    generator=generator, deadline=deadline, clock=clock)
        check_deadline(deadline, clock)
        context = self._contexts(hidden, spatial)
        if constraints.base.shape != (len(hidden), 7):
            raise ValueError('Constraint/context batch mismatch')
        budget = BudgetInputs(constraints)
        counts = torch.zeros_like(constraints.base)
        state = hidden[None]
        previous = torch.full((len(hidden),), 7, device=hidden.device, dtype=torch.long)
        rows, likelihood = [], []
        for index in range(64):
            check_deadline(deadline, clock)
            inputs = torch.cat((context[:, index], self.token(previous)), -1)
            inputs = inputs + self.budget_projection(budget.before(index, counts).to(inputs.dtype))
            encoded, state = self.decoder(inputs[:, None], state)
            allowed = constraints.allowed(index, counts)
            if not allowed.any(-1).all():
                raise ValueError('Private inventory has no feasible completion')
            logs = self.output(encoded[:, 0]).masked_fill(~allowed, -torch.inf).log_softmax(-1)
            chosen = torch.multinomial(logs.exp(), 1, generator=generator).squeeze(-1)
            rows.append(chosen)
            likelihood.append(logs.gather(1, chosen[:, None]).squeeze(-1))
            counts = constraints.advance(counts, index, chosen)
            if conditioned:
                previous = chosen
        result = torch.stack(rows, 1)
        constraints.parent.masks(result)
        for row, facts in zip(result.cpu().tolist(), constraints.facts):
            if analyze_placement(row, facts)['reasons']:
                raise AssertionError('Decoder emitted an invalid inventory')
        check_deadline(deadline, clock)
        return result, torch.stack(likelihood, 1).sum(1)
