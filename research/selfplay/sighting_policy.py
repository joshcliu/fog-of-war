"""Opt-in PPO policy with a private, stale-observation spatial cache.

The cache is carried in each player's explicit recurrent state, never in model
globals. It records observations, not current hidden truth. Existing Policy,
checkpoints, collectors and default deployment remain unchanged.
"""
import torch
from torch import nn
from .model import Policy
from .private import CHANNELS

ARCHITECTURE = 'private-sighting-policy-v1'


class SightingPolicy(Policy):
    def __init__(self, memory_size=128, *, use_sightings=False):
        super().__init__(memory_size)
        self.encoder[0] = nn.Conv2d(CHANNELS + 9, 32, 3, padding=1)
        self.register_buffer('sightings_enabled', torch.tensor(bool(use_sightings)))

    @classmethod
    def from_policy(cls, original, *, use_sightings=False):
        """Copy the learned policy exactly; new input weights start at zero."""
        model = cls(original.memory_size, use_sightings=use_sightings)
        state = {k: v.detach().cpu().clone() for k, v in original.state_dict().items()}
        weight = state['encoder.0.weight']
        if weight.shape[1] != CHANNELS:
            raise ValueError('Warm start must be the original private policy')
        state['encoder.0.weight'] = torch.cat((weight, weight.new_zeros((32, 9, 3, 3))), 1)
        state['sightings_enabled'] = model.sightings_enabled.clone()
        model.load_state_dict(state, strict=True)
        return model

    def initial_state(self, batch_size, device=None):
        memory = super().initial_state(batch_size, device)
        # Last-content values: 0 no enemy, 1..6 enemy types, 7 never observed.
        return torch.cat((memory, memory.new_full((batch_size, 64), 7),
                          memory.new_full((batch_size, 64), 64)), -1)

    def observe(self, features, hidden):
        if features.ndim != 4 or tuple(features.shape[1:]) != (CHANNELS, 8, 8):
            raise ValueError('Expected private observation features')
        if hidden.shape != (features.shape[0], self.memory_size + 128):
            raise ValueError('Expected independent player memory plus cache')
        last = hidden[:, self.memory_size:self.memory_size+64].reshape(-1, 8, 8).long()
        age = hidden[:, self.memory_size+64:].reshape(-1, 8, 8)
        enemy = features[:, 6:12]
        observed = torch.where(enemy.sum(1) > 0, enemy.argmax(1) + 1, 0)
        visible = features[:, 12] > 0
        last = torch.where(visible, observed, last)
        age = torch.where(visible, torch.zeros_like(age), (age+1).clamp_max(64))
        planes = torch.nn.functional.one_hot(last, 8).permute(0, 3, 1, 2).to(features.dtype)
        cache = torch.cat((planes, age[:, None]/64), 1)
        if not bool(self.sightings_enabled):
            cache = torch.zeros_like(cache)
        spatial = self.encoder(torch.cat((features, cache), 1))
        memory = self.memory(self.summary(spatial), hidden[:, :self.memory_size])
        state = torch.cat((memory, last.flatten(1).to(memory.dtype), age.flatten(1)), -1)
        return state, spatial.flatten(2).transpose(1, 2)

    def decision(self, hidden, spatial, actions, mask):
        return super().decision(hidden[:, :self.memory_size], spatial, actions, mask)


def load_sighting(path):
    checkpoint = torch.load(path, map_location='cpu', weights_only=True)
    if checkpoint.get('architecture') != ARCHITECTURE:
        raise ValueError('Not a sighting-policy checkpoint')
    model = SightingPolicy(checkpoint['memorySize'], use_sightings=checkpoint['useSightings'])
    model.load_state_dict(checkpoint['state'], strict=True)
    if bool(model.sightings_enabled) != checkpoint['useSightings']:
        raise ValueError('Input mode differs from checkpoint metadata')
    if not all(torch.isfinite(p).all() for p in model.parameters()):
        raise ValueError('Nonfinite policy checkpoint')
    return model.eval()
