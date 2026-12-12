"""Private-inventory-constrained proposals; no full-history certification.

Every prefix must admit a completion. Piece-type lower quotas, a pawn interval,
and the existing private occupancy constraints form a small matching problem.
The seven Hall subsets below solve its three restricted classes: pawns and the
two bishop colors. Other required pieces can use any available enemy slot.
"""
import time

import torch

from .inventory_feasibility import analyze_placement
from .joint_belief import Constraints

SUBSETS = ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0),
           (1, 0, 1), (0, 1, 1), (1, 1, 1))


def completion_possible(required, flexible, remaining, capacity, mandatory_capacity, mandatory):
    """Exact completion predicate for the declared slot/type constraints.

Required has final axis [pawn,bishop0,bishop1]. Capacity's final axis follows
SUBSETS. Mandatory slots cannot be empty. Nonrequired extra units may always
be knights; distinct original-pawn identities are accounted for by the quotas.
"""
    sets = torch.tensor(SUBSETS, device=required.device, dtype=required.dtype)
    demands = required @ sets.T
    outside = (demands - mandatory_capacity).clamp_min(0).amax(-1)
    return ((demands <= capacity).all(-1)
            & (required.sum(-1) + flexible <= remaining)
            & (remaining >= mandatory) & (remaining <= capacity[..., -1])
            & (outside <= remaining - mandatory))


class InventoryConstraints:
    def __init__(self, features, facts):
        if len(features) != len(facts):
            raise ValueError('One private inventory per context row required')
        self.parent = Constraints.from_private(features, [f.enemy_total for f in facts])
        self.facts = facts
        device = features.device
        size = len(facts)
        self.base = torch.zeros((size, 7), dtype=torch.long, device=device)
        # Categories P,N,B0,B1,R,Q,K. All known future pieces are counted now.
        indices = []
        for square in range(64):
            color = (square % 8 + square // 8) % 2
            indices.append([0, 0, 1, 2+color, 4, 5, 6])
        self.indices = torch.tensor(indices, device=device)
        for row, fact in enumerate(facts):
            if fact.ply < 0 or len(fact.captures) + fact.enemy_total != 16:
                raise ValueError('Inconsistent private capture ledger')
            for piece, actual_color in fact.captures:
                token = 'pnbrqk'.index(piece) + 1
                color = actual_color ^ int(not fact.side)
                category = 2+color if token == 3 else [0, 0, 1, 0, 4, 5, 6][token]
                self.base[row, category] += 1
            for square in range(64):
                token = int(self.parent.known[row, square])
                if token > 0:
                    self.base[row, self.indices[square, token]] += 1
        self.lower = torch.tensor([[max(0, 8-f.enemy_moves//5), 2, 1, 1, 2, 1, 1]
                                   for f in facts], device=device)
        self.upper = torch.tensor([8, 16, 16, 16, 16, 16, 1], device=device)
        square = torch.arange(64, device=device)
        color = (square % 8 + square // 8) % 2
        accepts = torch.stack(((square//8 > 0) & (square//8 < 7), color == 0, color == 1), -1)
        sets = torch.tensor(SUBSETS, device=device, dtype=torch.bool)
        unions = (accepts[:, None] & sets[None]).any(-1)
        available = self.parent.hidden & self.parent.can_enemy
        mandatory = self.parent.hidden & ~self.parent.can_empty
        def suffix(values):
            return values.flip(1).cumsum(1).flip(1) - values
        self.capacity = suffix((available[:, :, None] & unions[None]).long())
        self.mandatory_capacity = suffix((mandatory[:, :, None] & unions[None]).long())
        self.mandatory = suffix(mandatory.long())

    def advance(self, counts, index, tokens):
        occupied = (tokens > 0) & self.parent.hidden[:, index]
        delta = torch.zeros_like(counts)
        delta.scatter_(1, self.indices[index, tokens][:, None], occupied.long()[:, None])
        return counts + delta

    def allowed(self, index, counts):
        classes = torch.arange(7, device=counts.device)
        is_hidden = self.parent.hidden[:, index]
        occupied = (classes[None] > 0) & is_hidden[:, None]
        onehot = torch.nn.functional.one_hot(self.indices[index], 7)
        after = counts[:, None] + occupied[:, :, None].long() * onehot[None]
        combined = self.base[:, None] + after
        needed = (self.lower[:, None] - combined).clamp_min(0)
        remaining = self.parent.hidden_total[:, None] - after.sum(-1)
        feasible = completion_possible(needed[..., [0, 2, 3]], needed[..., [1, 4, 5, 6]].sum(-1),
            remaining, self.capacity[:, index, None], self.mandatory_capacity[:, index, None],
            self.mandatory[:, index, None])
        parent = self.parent.allowed(index, counts.sum(-1), counts[:, 6])
        return parent & feasible & (combined <= self.upper).all(-1)

    def masks(self, tokens):
        self.parent.masks(tokens)
        counts = torch.zeros_like(self.base)
        masks = []
        for index in range(64):
            allowed = self.allowed(index, counts)
            if not allowed.gather(1, tokens[:, index, None]).all():
                raise ValueError('Placement violates historical inventory completion')
            masks.append(allowed)
            counts = self.advance(counts, index, tokens[:, index])
        return torch.stack(masks, 1)


class ProposalDeadline(TimeoutError):
    pass


def check_deadline(deadline, clock):
    if deadline is not None and clock() >= deadline:
        raise ProposalDeadline('No complete proposal batch before deadline')


@torch.no_grad()
def sample(model, hidden, spatial, constraints, *, conditioned=True, generator=None,
           deadline=None, clock=time.monotonic):
    """No partial placement escapes on interruption. Caller retains its prior move."""
    check_deadline(deadline, clock)
    context = model._contexts(hidden, spatial)
    counts = torch.zeros_like(constraints.base)
    state = hidden[None]
    previous = torch.full((len(hidden),), 7, device=hidden.device, dtype=torch.long)
    rows, likelihood = [], []
    for index in range(64):
        check_deadline(deadline, clock)
        encoded, state = model.decoder(torch.cat((context[:, index], model.token(previous)), -1)[:, None], state)
        allowed = constraints.allowed(index, counts)
        if not allowed.any(-1).all():
            raise ValueError('Private inventory has no feasible completion')
        logs = model.output(encoded[:, 0]).masked_fill(~allowed, -torch.inf).log_softmax(-1)
        chosen = torch.multinomial(logs.exp(), 1, generator=generator).squeeze(-1)
        rows.append(chosen); likelihood.append(logs.gather(1, chosen[:, None]).squeeze(-1))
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


def log_prob(model, hidden, spatial, targets, constraints, *, conditioned=True):
    masks = constraints.masks(targets)
    raw = model.teacher_logits(hidden, spatial, targets, conditioned=conditioned)
    return raw.masked_fill(~masks, -torch.inf).log_softmax(-1).gather(2, targets[:, :, None]).squeeze(-1).sum(1)
