"""The registered loss difference, with conservative censored-label intervals."""
from pathlib import Path
import torch
from torch.nn import functional as F
from benchmarks.public_policy.learning_data import read

ARMS = ('absolute', 'paired')


def loss_per_parent(logits, bounds, arm):
    assert arm in ARMS and logits.ndim == 2 and logits.shape[1] == 2
    assert bounds.shape == (*logits.shape, 2)
    assert torch.isfinite(logits).all() and torch.isfinite(bounds).all()
    assert (bounds >= 0).all() and (bounds <= 1).all()
    assert (bounds[:, :, 0] <= bounds[:, :, 1]).all()
    if arm == 'absolute':
        target = logits.detach().sigmoid().clamp(min=bounds[:, :, 0], max=bounds[:, :, 1])
        return F.binary_cross_entropy_with_logits(logits, target, reduction='none').mean(-1)
    probability = logits.sigmoid()
    delta = probability[:, 1] - probability[:, 0]
    lower = bounds[:, 1, 0] - bounds[:, 0, 1]
    upper = bounds[:, 1, 1] - bounds[:, 0, 0]
    target = delta.detach().clamp(min=lower, max=upper)
    return (delta - target).square()


def selection_key(arm):
    assert arm in ARMS
    return 'brierUpper' if arm == 'absolute' else 'gapMseUpper'


def training_data(out):
    """A fitting invocation never opens test. Test belongs to sealed evaluation."""
    out = Path(out)
    return read(out / 'data/train.json'), read(out / 'data/validation.json')


def sealed_test(out, seeds):
    out = Path(out)
    keys = {f'{arm}-{seed}' for arm in ARMS for seed in seeds}
    selected = read(out / 'selected-before-test.json')
    assert set(selected) == keys and all(selected[k] for k in keys), 'Unsealed test access'
    return read(out / 'data/test.json')
