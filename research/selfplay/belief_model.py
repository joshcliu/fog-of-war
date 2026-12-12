"""Private-history hidden-square marginals, not a joint board sampler.

Targets and referee objects never enter this module's inference interface.
Both ablations have identical parameters; reset mode removes recurrent history.
"""
import numpy as np
import torch
from torch import nn
from .private import CHANNELS


class HiddenSquares(nn.Module):
    def __init__(self, memory_size=64):
        super().__init__()
        self.memory_size = memory_size
        self.encoder = nn.Sequential(nn.Conv2d(CHANNELS, 16, 3, padding=1), nn.ReLU(),
                                     nn.Conv2d(16, 16, 3, padding=1), nn.ReLU())
        self.summary = nn.Sequential(nn.Flatten(), nn.Linear(16*64, memory_size), nn.Tanh())
        self.memory = nn.GRUCell(memory_size, memory_size)
        self.square = nn.Embedding(64, 8)
        self.decoder = nn.Sequential(nn.Linear(memory_size+16+8, 32), nn.ReLU(), nn.Linear(32, 7))

    def observe(self, features, hidden, *, reset=False):
        spatial = self.encoder(features)
        previous = torch.zeros_like(hidden) if reset else hidden
        updated = self.memory(self.summary(spatial), previous)
        return updated, spatial.flatten(2).transpose(1, 2)

    def decode(self, hidden, spatial):
        coordinates = self.square(torch.arange(64, device=hidden.device))
        return self.decoder(torch.cat((hidden[:, None].expand(-1, 64, -1), spatial,
                                      coordinates[None].expand(hidden.shape[0], -1, -1)), -1))

    def sequence(self, features, *, reset=False):
        if features.ndim != 5 or tuple(features.shape[2:]) != (CHANNELS, 8, 8):
            raise ValueError('Expected time/batch/private-channel/8/8 inputs')
        hidden = features.new_zeros((features.shape[1], self.memory_size))
        states, spatial = [], []
        for event in features:
            hidden, encoded = self.observe(event, hidden, reset=reset)
            states.append(hidden); spatial.append(encoded)
        return torch.stack(states), torch.stack(spatial)


def private_batch(model, episodes, *, reset=False):
    """Replay complete private streams; select only recorded own decision times."""
    if not episodes: raise ValueError('Need complete private episodes')
    for episode in episodes: episode.validate()
    device = next(model.parameters()).device
    features = np.zeros((max(len(e.features) for e in episodes), len(episodes), CHANNELS, 8, 8), np.float32)
    for i, episode in enumerate(episodes): features[:len(episode.features), i] = episode.features
    states, spatial = model.sequence(torch.as_tensor(features, device=device), reset=reset)
    times = torch.as_tensor(np.concatenate([e.decision_steps for e in episodes]), device=device)
    players = torch.as_tensor(np.concatenate([np.full(len(e.selected), i, np.int64)
                                               for i, e in enumerate(episodes)]), device=device)
    return model.decode(states[times, players], spatial[times, players])


def hidden_loss(logits, targets, masks, decision_counts):
    """Uniform hidden-square mean per decision, then decision mean per game."""
    if (logits.ndim != 3 or logits.shape[1:] != (64, 7) or targets.shape != logits.shape[:2]
            or masks.shape != targets.shape or masks.dtype != torch.bool
            or sum(decision_counts) != len(logits) or any(n <= 0 for n in decision_counts)):
        raise ValueError('Misaligned hidden-square supervision')
    valid = masks.any(-1)
    if any(not group.any() for group in valid.split(decision_counts)):
        raise ValueError('Every training game needs at least one hidden-square target')
    selected = targets[masks]
    if not ((selected >= 0) & (selected < 7)).all(): raise ValueError('Invalid hidden-square class')
    # Visible squares are ignored, including any sentinel labels there.
    safe_targets = targets.masked_fill(~masks, 0)
    terms = torch.nn.functional.cross_entropy(logits.transpose(1, 2), safe_targets, reduction='none')
    per_decision = (terms*masks).sum(-1)/masks.sum(-1).clamp_min(1)
    return torch.stack([part[keep].mean() for part,keep in
                        zip(per_decision.split(decision_counts),valid.split(decision_counts))]).mean()
