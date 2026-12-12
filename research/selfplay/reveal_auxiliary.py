"""Optional training objective for the private policy's memory.

Predict the post-move view from the pre-move state and the executed own move.
Only the target builder reads the later observation. The playing policy does
not depend on this module, and its exported state dict needs no extra weights.
"""
import torch
from torch import nn
from torch.nn import functional as F


# -2 = already visible (ignored), -1 = still hidden. Own pieces share a class.
REVEALED = "-pnbrqkO"


def post_move_targets(before: str, after: str, white: bool) -> list[int]:
    if len(before) != 64 or len(after) != 64:
        raise ValueError("Expected two 64-square private observations")
    targets = [-2] * 64
    for square, pair in enumerate(zip(before, after)):
        old, new = pair
        if old != "?":
            continue
        canonical = square if white else square ^ 56
        symbol = new if white else new.swapcase()
        if symbol == "?":
            targets[canonical] = -1
        else:
            targets[canonical] = REVEALED.index("O" if symbol.isupper() else symbol)
    return targets


class RevealHead(nn.Module):
    """Predict visibility and the piece identity conditional on a reveal."""

    def __init__(self, memory_size=128):
        super().__init__()
        self.square = nn.Embedding(64, 8)
        self.promotion = nn.Embedding(5, 4)
        self.context = nn.Linear(memory_size + 20, 32)
        self.local = nn.Linear(32 + 8, 32)
        self.outputs = nn.Linear(32, 1 + len(REVEALED))

    def forward(self, memory, spatial, own_action):
        origin, target, promotion = own_action.unbind(-1)
        move = torch.cat((self.square(origin), self.square(target), self.promotion(promotion)), dim=-1)
        context = self.context(torch.cat((memory, move), dim=-1))
        squares = self.square.weight.expand(memory.shape[0], -1, -1)
        locations = self.local(torch.cat((spatial, squares), dim=-1))
        return self.outputs(F.relu(context[:, None, :] + locations))


def reveal_loss(logits, targets):
    """Score visibility on previously hidden squares and identity on reveals."""
    known_later = targets >= 0
    eligible = targets >= -1
    visibility = F.binary_cross_entropy_with_logits(
        logits[..., 0], known_later.to(logits.dtype), reduction="none")
    identity = F.cross_entropy(logits[..., 1:].transpose(1, 2),
                               targets.clamp_min(0), reduction="none")
    return ((visibility * eligible).sum() / eligible.sum().clamp_min(1) +
            (identity * known_later).sum() / known_later.sum().clamp_min(1))
