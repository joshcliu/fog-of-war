"""Conditional scores over retained placements, learned with marginal labels.

Targets belong only in the training loss. The scorer sees frozen private-history
activations and candidate placements, never referee information or the outcome.
This module has no bot hook and no trained release weights.
"""
import torch
from torch import nn
from torch.nn import functional as F


def root_weights(scores, multiplicity, valid, uniform_fraction=.5):
    if not 0 < uniform_fraction <= 1:
        raise ValueError('A positive uniform component is required')
    if scores.ndim != 2 or scores.shape != multiplicity.shape or scores.shape != valid.shape:
        raise ValueError('Root tensors must have matching batch/root dimensions')
    if valid.dtype != torch.bool or not valid.any(1).all():
        raise ValueError('Every context requires at least one valid root')
    if multiplicity.dtype != torch.long or (multiplicity[valid] < 1).any() or not torch.isfinite(scores[valid]).all():
        raise ValueError('Invalid scores or placement multiplicities')
    adjusted = scores - multiplicity.to(scores.dtype).clamp_min(1).log()
    mass = torch.softmax(adjusted.masked_fill(~valid, -torch.inf), 1)
    uniform = valid.to(scores.dtype) / valid.sum(1, keepdim=True)
    return uniform_fraction * uniform + (1-uniform_fraction) * mass


class RootMarginalScorer(nn.Module):
    """38,529 parameters; shared root encoder, invariant to candidate ordering."""
    def __init__(self):
        super().__init__()
        self.placement = nn.Linear(64*7, 64)
        self.joint = nn.Linear(64+64+64+7*16, 32)
        self.output = nn.Linear(32, 1)
        # Start from the structure-only prior, with no arbitrary initial ranking.
        nn.init.zeros_(self.output.weight)
        nn.init.zeros_(self.output.bias)

    def forward(self, history, spatial, tokens, multiplicity, valid):
        if tokens.ndim != 3 or tokens.shape[-1] != 64 or tokens.dtype != torch.long:
            raise ValueError('Expected B,R,64 integral placements')
        b,r,_ = tokens.shape
        if history.shape != (b,64) or spatial.shape != (b,64,16) or valid.shape != (b,r):
            raise ValueError('Private activation and placement dimensions differ')
        if ((tokens < 0) | (tokens > 6)).any():
            raise ValueError('Invalid candidate piece class')
        onehot = F.one_hot(tokens,7).to(history.dtype)
        position = torch.relu(self.placement(onehot.flatten(2)))
        conditioned = torch.einsum('brqc,bqf->brcf',onehot,spatial).flatten(2) / 64
        private = history[:,None].expand(-1,r,-1)
        scores = self.output(torch.relu(self.joint(torch.cat((private,position,private*position,conditioned),2)))).squeeze(-1)
        return root_weights(scores,multiplicity,valid)


def marginal_probabilities(alpha,tokens):
    if alpha.shape != tokens.shape[:2] or tokens.shape[-1] != 64:
        raise ValueError('Weight/placement dimensions differ')
    return torch.einsum('br,brqc->bqc',alpha,F.one_hot(tokens,7).to(alpha.dtype))


def marginal_loss(alpha,tokens,target,hidden):
    """Per-context proper Brier loss; target need not occur in the root set."""
    if target.shape != hidden.shape or target.shape != (tokens.shape[0],64):
        raise ValueError('Label and private hidden-mask dimensions differ')
    if target.dtype != torch.long or hidden.dtype != torch.bool or not hidden.any(1).all():
        raise ValueError('Expected valid nonempty hidden-square labels')
    prediction = marginal_probabilities(alpha,tokens)
    squared = (prediction-F.one_hot(target,7).to(alpha.dtype)).square().sum(2)
    return (squared*hidden).sum(1) / hidden.sum(1)
