"""Order-aware private inventory constraints; no model or playing-bot hook.

Coordinates always retain their original canonical meaning. Only the order in
which unobserved placements are generated changes. Every proposed prefix must
still admit a completion satisfying the same necessary inventory constraints.
"""
import time
import torch
from .inventory_decoder import InventoryConstraints, SUBSETS, completion_possible, check_deadline


class OrderedInventory:
    def __init__(self, features, facts, order):
        if (not isinstance(order, (list, tuple)) or len(order) != 64
                or any(type(i) is not int for i in order) or sorted(order) != list(range(64))):
            raise ValueError('Order must be an explicit permutation of 64 canonical squares')
        self.order = tuple(order)
        self.original = InventoryConstraints(features, facts)
        self.base = self.original.base
        self.lower, self.upper = self.original.lower, self.original.upper
        self.parent = self.original.parent
        self.indices = self.original.indices
        self.steps = torch.tensor(order, device=features.device)
        square = torch.arange(64, device=features.device)
        color = (square//8 + square%8) % 2
        accepts = torch.stack(((square//8 > 0) & (square//8 < 7), color == 0, color == 1), -1)
        subsets = torch.tensor(SUBSETS, dtype=torch.bool, device=features.device)
        unions = (accepts[:,None] & subsets[None]).any(-1)[self.steps]
        available = (self.parent.hidden & self.parent.can_enemy)[:,self.steps]
        mandatory = (self.parent.hidden & ~self.parent.can_empty)[:,self.steps]
        def inclusive(values): return values.flip(1).cumsum(1).flip(1)
        self.capacity_inclusive = inclusive((available[:,:,None] & unions[None]).long())
        self.mandatory_capacity_inclusive = inclusive((mandatory[:,:,None] & unions[None]).long())
        self.mandatory_inclusive = inclusive(mandatory.long())
        self.capacity = self.capacity_inclusive - (available[:,:,None] & unions[None]).long()
        self.mandatory_capacity = self.mandatory_capacity_inclusive - (mandatory[:,:,None] & unions[None]).long()
        self.mandatory = self.mandatory_inclusive - mandatory.long()
        self.slots = inclusive(available.long()) - available.long()

    def advance(self, counts, step, tokens):
        return self.original.advance(counts, self.order[step], tokens)

    def allowed(self, step, counts):
        if not 0 <= step < 64 or counts.shape != self.base.shape or counts.dtype != torch.long:
            raise ValueError('Expected current step and B,7 integer prefix counts')
        square = self.order[step]
        classes = torch.arange(7, device=counts.device)
        hidden = self.parent.hidden[:,square]
        occupied = (classes[None] > 0) & hidden[:,None]
        after = counts[:,None] + occupied[:,:,None].long() * torch.nn.functional.one_hot(self.indices[square],7)[None]
        combined = self.base[:,None] + after
        needed = (self.lower[:,None] - combined).clamp_min(0)
        remaining = self.parent.hidden_total[:,None] - after.sum(-1)
        feasible = completion_possible(needed[...,[0,2,3]],needed[...,[1,4,5,6]].sum(-1),remaining,
            self.capacity[:,step,None],self.mandatory_capacity[:,step,None],self.mandatory[:,step,None])
        left = self.parent.hidden_total[:,None] - counts.sum(-1)[:,None] - (classes > 0).long()
        kings = self.parent.hidden_kings[:,None] - counts[:,6,None] - (classes == 6).long()
        parent = ((left >= 0) & (kings >= 0) & (left >= kings) & (left <= self.slots[:,step,None])
                  & (left >= self.mandatory[:,step,None]))
        parent &= torch.where(classes[None] == 0, self.parent.can_empty[:,square,None],self.parent.can_enemy[:,square,None])
        if square//8 in (0,7): parent[:,1] = False
        parent = torch.where(hidden[:,None],parent,classes[None] == self.parent.known[:,square,None])
        return parent & feasible & (combined <= self.upper).all(-1)

    def masks(self, tokens, *, deadline=None, clock=time.monotonic):
        if (tokens.shape != self.parent.known.shape or tokens.dtype != torch.long
                or not ((tokens >= 0) & (tokens < 7)).all()):
            raise ValueError('Expected B,64 integral tokens in canonical square coordinates')
        result = torch.empty((*tokens.shape,7),dtype=torch.bool,device=tokens.device)
        counts = torch.zeros_like(self.base)
        for step,square in enumerate(self.order):
            check_deadline(deadline,clock)
            allowed = self.allowed(step,counts)
            if not allowed.gather(1,tokens[:,square,None]).all():
                raise ValueError('Placement violates private ordered inventory completion')
            result[:,square] = allowed
            counts = self.advance(counts,step,tokens[:,square])
        check_deadline(deadline,clock)
        return result

    @staticmethod
    def _features(counts,base,lower,upper,total,capacity,mandatory_capacity,mandatory):
        combined=base+counts
        return torch.cat(((lower-combined).clamp_min(0).float()/16,(upper-combined).float()/16,
            (total-counts.sum(-1))[...,None].float()/16,capacity.float()/64,
            mandatory_capacity.float()/64,mandatory[...,None].float()/64),-1)

    def budget_before(self,step,counts):
        if not 0 <= step < 64 or counts.shape != self.base.shape or counts.dtype != torch.long:
            raise ValueError('Expected current step and B,7 integer prefix counts')
        return self._features(counts,self.base,self.lower,self.upper,self.parent.hidden_total,
            self.capacity_inclusive[:,step],self.mandatory_capacity_inclusive[:,step],self.mandatory_inclusive[:,step])

    def budget_teacher(self,tokens):
        """Return B,64,30 in *generation order*, using only preceding tokens."""
        if (tokens.shape != self.parent.known.shape or tokens.dtype != torch.long
                or not ((tokens >= 0) & (tokens < 7)).all()):
            raise ValueError('Expected canonical B,64 placement tokens')
        sequence=tokens[:,self.steps]
        categories=self.indices[self.steps[None],sequence]
        delta=torch.nn.functional.one_hot(categories,7) * ((sequence > 0) & self.parent.hidden[:,self.steps])[:,:,None]
        counts=delta.cumsum(1)-delta
        return self._features(counts,self.base[:,None],self.lower[:,None],self.upper,self.parent.hidden_total[:,None],
            self.capacity_inclusive,self.mandatory_capacity_inclusive,self.mandatory_inclusive)
