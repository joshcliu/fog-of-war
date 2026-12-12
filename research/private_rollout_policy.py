"""Experimental restricted-observation rollout policy; no production integration.

The policy deliberately has no previous action, clock, stale sightings or
recurrent state. Rule metadata is privately known, not a raw hidden FEN.
Training and inference use the same restriction. This does not assert that
Fog of War is Markov in these inputs or that the resulting policy is strong.
"""
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.learning_model import Policy

FIELDS = frozenset(('side', 'view', 'rights', 'ep', 'ply', 'legal'))


def feature(private):
    if set(private) != FIELDS:
        raise ValueError('Expected only the restricted private-policy schema')
    if private['side'] not in ('white', 'black') or len(private['view']) != 64:
        raise ValueError('Invalid private observation')
    if any(c not in '?-PNBRQKpnbrqk' for c in private['view']):
        raise ValueError('Invalid visible piece')
    # Fixed placeholders exist only for the frozen tensor encoder. The model
    # masks their channels too, so inference cannot accidentally consume them.
    return dict(private, previousView=None, memory='?' * 64, ages=[0] * 64,
                lastOwnMove=None, clock=0.)


def private_arrays(rows):
    return arrays([{'features': feature(row)} for row in rows])


class RestrictedPolicy(Policy):
    def __init__(self):
        super().__init__('current')

    def forward(self, features, actions, descriptors, mask):
        visible = features.clone()
        visible[:, 16:19] = 0  # Previous own move and clock.
        return super().forward(visible, actions, descriptors, mask)


def model(arm):
    if arm == 'restricted':
        return RestrictedPolicy()
    if arm == 'current':
        return Policy('current')
    raise ValueError(arm)
