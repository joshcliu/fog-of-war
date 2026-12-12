"""Recurrent policy/value model; accepts private feature tensors only."""
import torch
from torch import nn

from .private import CHANNELS


class Policy(nn.Module):
    def __init__(self, memory_size=128):
        super().__init__()
        self.memory_size = memory_size
        self.encoder = nn.Sequential(nn.Conv2d(CHANNELS, 32, 3, padding=1), nn.ReLU(),
                                     nn.Conv2d(32, 32, 3, padding=1), nn.ReLU())
        self.summary = nn.Sequential(nn.Flatten(), nn.Linear(32 * 64, memory_size), nn.Tanh())
        self.memory = nn.GRUCell(memory_size, memory_size)
        self.promotion = nn.Embedding(5, 8)
        # Local features can be identical at different hidden/empty locations.
        # Explicit canonical coordinates let private memory distinguish them.
        self.square = nn.Embedding(64, 8)
        self.actor = nn.Sequential(nn.Linear(memory_size + 64 + 8 + 16, 128), nn.ReLU(), nn.Linear(128, 1))
        self.value = nn.Sequential(nn.Linear(memory_size, 64), nn.ReLU(), nn.Linear(64, 1), nn.Tanh())

    def initial_state(self, batch_size, device=None):
        return torch.zeros(batch_size, self.memory_size, device=device or next(self.parameters()).device)

    def observe(self, features, hidden):
        spatial = self.encoder(features)
        hidden = self.memory(self.summary(spatial), hidden)
        return hidden, spatial.flatten(2).transpose(1, 2)

    def decision(self, hidden, spatial, actions, mask):
        if mask.ndim != 2 or mask.dtype != torch.bool or not mask.any(dim=1).all():
            raise ValueError("Each decision requires at least one legal action")
        origin = spatial.gather(1, actions[:, :, 0, None].expand(-1, -1, 32))
        target = spatial.gather(1, actions[:, :, 1, None].expand(-1, -1, 32))
        joined = torch.cat((hidden[:, None, :].expand(-1, actions.shape[1], -1), origin, target,
                            self.promotion(actions[:, :, 2]), self.square(actions[:, :, 0]),
                            self.square(actions[:, :, 1])), dim=-1)
        logits = self.actor(joined).squeeze(-1).masked_fill(~mask, -torch.inf)
        return logits, self.value(hidden).squeeze(-1)

    def sequence(self, features, initial=None):
        """Replay T,B,C,H,W private events in exactly their rollout order.

        One sequence belongs to one player per game. Reset by supplying a fresh
        initial state; do not concatenate unrelated games without explicit resets.
        """
        hidden = self.initial_state(features.shape[1], features.device) if initial is None else initial
        states, spatial = [], []
        for event in features:
            hidden, encoded = self.observe(event, hidden)
            states.append(hidden)
            spatial.append(encoded)
        return torch.stack(states), torch.stack(spatial)
