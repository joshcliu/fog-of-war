"""Order-conditioned placement proposals; no playing-bot integration.

The same neural parameters can score either direction. Coordinates and private
history never rotate: only the sequence consumed by the placement GRU changes.
A mixture is a probability distribution over generation directions, not a
selection of whichever sampled board looks best. Neither direction certifies
full historical compatibility, castling rights or en-passant state.
"""
import math
import time

import torch

from .budget_belief import BudgetBelief
from .inventory_decoder import check_deadline
from .inventory_feasibility import analyze_placement
from .ordered_inventory import OrderedInventory

FORWARD = tuple(range(64))
REVERSE = tuple(reversed(FORWARD))


class OrderedBudgetBelief(BudgetBelief):
    """No added parameters; explicit private constraints carry the order."""

    def teacher_logits(self, hidden, spatial, targets, *, constraints,
                       use_budget=True, conditioned=True):
        context = self._contexts(hidden, spatial)
        if (targets.shape != context.shape[:2] or targets.dtype != torch.long
                or not ((targets >= 0) & (targets < 7)).all()
                or constraints.base.shape != (len(hidden), 7)):
            raise ValueError('Expected matching private contexts and canonical B,64 tokens')
        order = constraints.steps
        sequence = targets[:, order]
        previous = torch.full_like(sequence, 7)
        if conditioned:
            previous[:, 1:] = sequence[:, :-1]
        inputs = torch.cat((context[:, order], self.token(previous)), -1)
        if use_budget:
            inputs = inputs + self.budget_projection(constraints.budget_teacher(targets).to(inputs.dtype))
        encoded, _ = self.decoder(inputs, hidden[None])
        # Differentiable inverse permutation restores physical square indexing.
        return self.output(encoded)[:, torch.argsort(order)]

    def log_prob(self, hidden, spatial, targets, constraints, *, use_budget=True,
                 conditioned=True, deadline=None, clock=time.monotonic):
        masks = constraints.masks(targets, deadline=deadline, clock=clock)
        raw = self.teacher_logits(hidden, spatial, targets, constraints=constraints,
                                  use_budget=use_budget, conditioned=conditioned)
        result = raw.masked_fill(~masks, -torch.inf).log_softmax(-1).gather(2, targets[:, :, None]).squeeze(-1).sum(1)
        check_deadline(deadline, clock)
        return result

    @torch.no_grad()
    def sample(self, hidden, spatial, constraints, *, use_budget=True,
               conditioned=True, generator=None, deadline=None, clock=time.monotonic):
        """Return canonical tokens and their *component* joint log probability."""
        check_deadline(deadline, clock)
        context = self._contexts(hidden, spatial)
        if constraints.base.shape != (len(hidden), 7):
            raise ValueError('Constraint/context batch mismatch')
        state = hidden[None]
        counts = torch.zeros_like(constraints.base)
        previous = torch.full((len(hidden),), 7, device=hidden.device, dtype=torch.long)
        tokens = torch.empty((len(hidden), 64), device=hidden.device, dtype=torch.long)
        likelihood = hidden.new_zeros(len(hidden))
        for step, square in enumerate(constraints.order):
            check_deadline(deadline, clock)
            inputs = torch.cat((context[:, square], self.token(previous)), -1)
            if use_budget:
                inputs = inputs + self.budget_projection(constraints.budget_before(step, counts).to(inputs.dtype))
            encoded, state = self.decoder(inputs[:, None], state)
            allowed = constraints.allowed(step, counts)
            if not allowed.any(-1).all():
                raise ValueError('Private inventory has no feasible completion')
            logs = self.output(encoded[:, 0]).masked_fill(~allowed, -torch.inf).log_softmax(-1)
            chosen = torch.multinomial(logs.exp(), 1, generator=generator).squeeze(-1)
            tokens[:, square] = chosen
            likelihood += logs.gather(1, chosen[:, None]).squeeze(-1)
            counts = constraints.advance(counts, step, chosen)
            if conditioned:
                previous = chosen
        constraints.parent.masks(tokens)
        for row, facts in zip(tokens.cpu().tolist(), constraints.original.facts):
            if analyze_placement(row, facts)['reasons']:
                raise AssertionError('Decoder emitted an invalid inventory')
        check_deadline(deadline, clock)
        return tokens, likelihood

    def mixture_log_prob(self, hidden, spatial, targets, features, facts, *,
                         use_budget=True, conditioned=True, deadline=None, clock=time.monotonic):
        """Exact 50/50 mixture density, not the mean of component log densities."""
        values = []
        for order in (FORWARD, REVERSE):
            check_deadline(deadline, clock)
            constraints = OrderedInventory(features, facts, order)
            values.append(self.log_prob(hidden, spatial, targets, constraints,
                use_budget=use_budget, conditioned=conditioned, deadline=deadline, clock=clock))
        result = torch.logaddexp(values[0], values[1]) - math.log(2.)
        check_deadline(deadline, clock)
        return result

    @torch.no_grad()
    def sample_mixture(self, hidden, spatial, features, facts, *, generator=None,
                       use_budget=True, conditioned=True, deadline=None, clock=time.monotonic):
        """One independent fair direction draw per row; return marginal density.

        Inputs contain private history encodings/current facts, never targets.
        All rows and the density must complete before any result is published.
        Direction choices are returned for provenance (0 forward, 1 reverse).
        """
        check_deadline(deadline, clock)
        if len(hidden) == 0 or len(features) != len(hidden) or len(facts) != len(hidden):
            raise ValueError('Expected nonempty matching private contexts and facts')
        directions = torch.randint(2, (len(hidden),), device=hidden.device, generator=generator)
        tokens = torch.empty((len(hidden), 64), device=hidden.device, dtype=torch.long)
        for direction, order in enumerate((FORWARD, REVERSE)):
            indices = torch.where(directions == direction)[0]
            if not len(indices):
                continue
            check_deadline(deadline, clock)
            selected_facts = [facts[i] for i in indices.cpu().tolist()]
            constraints = OrderedInventory(features[indices], selected_facts, order)
            chosen, _ = self.sample(hidden[indices], spatial[indices], constraints,
                use_budget=use_budget, conditioned=conditioned, generator=generator,
                deadline=deadline, clock=clock)
            tokens[indices] = chosen
        logs = self.mixture_log_prob(hidden, spatial, tokens, features, facts,
            use_budget=use_budget, conditioned=conditioned, deadline=deadline, clock=clock)
        check_deadline(deadline, clock)
        return tokens, logs, directions
