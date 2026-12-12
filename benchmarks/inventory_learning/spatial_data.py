"""Matched spatial-context experiment; preserve previous budget studies."""
from benchmarks.inventory_learning import budget_data as parent
from benchmarks.inventory_learning.budget_data import load_games, game_loss, metric, read, save, sha, ROOT
from research.selfplay.spatial_belief import SpatialBelief

ARMS = ('raw', 'budget', 'spatial')


def modes(arm):
    if arm not in ARMS:
        raise ValueError('Unknown spatial comparison arm')
    return dict(attention_enabled=arm == 'spatial', use_budget=arm != 'raw')


def make_model(arm):
    return SpatialBelief(attention_enabled=modes(arm)['attention_enabled'])


def mapped_arm(arm):
    modes(arm)
    return 'raw' if arm == 'raw' else 'budget'


def check_model(model, arm):
    if model.attention_enabled is not modes(arm)['attention_enabled']:
        raise ValueError('Model attention mode disagrees with registered arm')


def batch(model, games, device, arm):
    check_model(model, arm)
    return parent.batch(model, games, device, mapped_arm(arm))


def predict(model, games, arm, device='cpu', batch_games=4):
    check_model(model, arm)
    return parent.predict(model, games, mapped_arm(arm), device, batch_games)


def check_gradients(model, arm):
    for name, parameter in model.named_parameters():
        expected = not ((name.startswith('context_') and arm != 'spatial') or
                        (name == 'budget_projection.weight' and arm == 'raw'))
        if (parameter.grad is not None) != expected:
            raise AssertionError('Unexpected gradient path: '+name+' arm='+arm)
