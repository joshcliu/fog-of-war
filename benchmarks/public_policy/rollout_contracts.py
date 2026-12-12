"""Private-input and matched-model contracts for the rollout-policy ablation."""
from copy import deepcopy
import torch
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.foundation_review import synthetic_controls
from research.private_rollout_policy import FIELDS, model, private_arrays, feature


def run(seed, rows):
    torch.manual_seed(seed)
    control = model('current'); restricted = model('restricted')
    restricted.load_state_dict(control.state_dict())
    checked = 0
    for row in rows[:64]:
        original = row['features']; x = arrays([row])
        expected = [v.clone() for v in x]; expected[0][:, 16:19] = 0
        reduced = {k: original[k] for k in FIELDS}
        with torch.no_grad():
            a = restricted(*x)
            assert torch.equal(a, control(*expected))
            assert torch.equal(a, restricted(*private_arrays([reduced])))
            changed = deepcopy(original)
            changed.update(lastOwnMove='a1h8', clock=599., previousView='!'*64,
                           memory='q'*64, ages=[128]*64)
            assert torch.equal(a, restricted(*arrays([{'features': changed}])))
            perm = torch.arange(x[1].shape[1]-1, -1, -1)
            b = restricted(x[0], x[1][:, perm], x[2][:, perm], x[3][:, perm])
            assert torch.allclose(b, a[:, perm], atol=2e-7, rtol=0)
            assert torch.isfinite(a).all() and (a > 0).all()
        for forbidden in ('board', 'history', 'clock', 'lastOwnMove', 'result'):
            try: feature(dict(reduced, **{forbidden: 'forbidden'}))
            except ValueError: pass
            else: raise AssertionError(forbidden)
        checked += 1
    # The dropped channels cannot affect training gradients either.
    x = arrays(rows[:8]); p = restricted(*x); p[:, 0].log().sum().backward()
    grad = restricted.encoder[0].weight.grad
    assert torch.count_nonzero(grad[:, 16:19]) == 0
    assert all(torch.isfinite(p.grad).all() for p in restricted.parameters() if p.grad is not None)
    return dict(passed=True, checkedRows=checked, identicalMaskedControl=True,
                omittedHistoryInvariant=True, strictSchema=True,
                permutationPassed=True, gradientPassed=True,
                rules=synthetic_controls())
