"""Synthetic objective and privacy qualification; never fits fresh outcomes."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import torch
from benchmarks.action_value.features import extract, privacy_contract
from benchmarks.action_value.model import ActionValue, arrays, contracts as model_contracts
from benchmarks.action_value.storage import read, sha
from benchmarks.paired_advantage import objective
from benchmarks.paired_advantage.metrics import mean_bounds, gap_bounds, gap_error, brier_bounds, score, weights, compare
from benchmarks.paired_advantage.partition import contracts as partition_contracts
from benchmarks.public_policy.learning_data import save


def contracts(plan, out):
    out.mkdir(exist_ok=False)
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    logits = torch.zeros((1, 2), requires_grad=True)
    exact = torch.tensor([[[0., 0.], [1., 1.]]])
    pair = objective.loss_per_parent(logits, exact, 'paired')
    assert torch.equal(pair, torch.ones(1))
    pair.sum().backward()
    assert torch.equal(logits.grad, torch.tensor([[.5, -.5]]))
    absolute = objective.loss_per_parent(logits.detach(), exact, 'absolute')
    assert abs(absolute.item() - math.log(2)) < 1e-7
    for arm in objective.ARMS:
        value = torch.tensor([[.7, -.4]], requires_grad=True)
        loss = objective.loss_per_parent(value, exact, arm)
        reverse = objective.loss_per_parent(value[:, [1, 0]], exact[:, [1, 0]], arm)
        assert torch.allclose(loss, reverse, atol=1e-7, rtol=1e-7)
        unknown = torch.tensor([[[0., 1.], [0., 1.]]])
        zero = objective.loss_per_parent(value, unknown, arm)
        zero.sum().backward()
        assert torch.equal(value.grad, torch.zeros_like(value))
        if arm == 'paired':
            assert zero.item() == 0
    a = torch.logit(torch.tensor([[.2, .4]]))
    b = torch.logit(torch.tensor([[.5, .7]]))
    assert torch.allclose(objective.loss_per_parent(a, exact, 'paired'),
                          objective.loss_per_parent(b, exact, 'paired'), atol=1e-7)
    assert mean_bounds([1.] * 15 + [None]) == (15 / 16, 1.)
    censored = dict(group='x', outcomes=[[1.] * 16, [None] * 16])
    assert gap_bounds(censored) == (-1., 0.)
    assert gap_error(censored, [.5, .5]) == (0., 1.)
    assert brier_bounds(censored, [.5, .5]) == (.125, .25)
    perfect = [dict(group=str(i), outcomes=[[0.] * 16, [1.] * 16]) for i in range(4)]
    assert compare(perfect, [[0., 1.]] * 4, [[.5, .5]] * 4, 100380099)['passed']
    assert weights([perfect[0], perfect[0], perfect[1]]) == [.75, .75, 1.5]
    metric = score(perfect, [[0., 1.]] * 4)
    assert metric['gapMseUpper'] == metric['brierUpper'] == 0 and metric['scoreLower'] == 1
    assert objective.selection_key('absolute') == 'brierUpper'
    assert objective.selection_key('paired') == 'gapMseUpper'
    # Verify the fitting/evaluation helpers' actual reads, without any corpus files.
    accesses = []
    saved_read = objective.read
    selections = {}
    def guarded_read(path):
        path = Path(path)
        accesses.append(path.name)
        if path.name == 'selected-before-test.json':
            return deepcopy(selections)
        if path.name == 'test.json':
            assert len(selections) == 4, 'Unsealed test opened'
        return []
    try:
        objective.read = guarded_read
        assert objective.training_data(out) == ([], [])
        assert accesses == ['train.json', 'validation.json']
        for missing in range(4):
            keys = [f'{arm}-{seed}' for arm in objective.ARMS for seed in (1, 2)]
            selections = {k: dict(epoch=1) for k in keys[:missing]}
            before = accesses.count('test.json')
            try:
                objective.sealed_test(out, (1, 2))
            except AssertionError:
                pass
            else:
                raise AssertionError('Incomplete fit seal admitted test')
            assert accesses.count('test.json') == before
        selections = {k: dict(epoch=1) for k in keys}
        assert objective.sealed_test(out, (1, 2)) == [] and accesses[-1] == 'test.json'
    finally:
        objective.read = saved_read
    teacher_path = ROOT / plan['learning']['teacher']['checkpoint']
    assert sha(teacher_path) == plan['learning']['teacher']['sha256']
    teacher = torch.load(teacher_path, map_location='cpu', weights_only=True)
    features = []
    for name in plan['developmentParents']:
        parent = read(ROOT / name)
        privacy_contract(parent)
        features.append(extract(parent))
    base = model_contracts(features, teacher['state'], plan['learning']['contractSeed'])
    x = arrays(features)
    starts = {}
    steps = {}
    for arm in objective.ARMS:
        torch.manual_seed(plan['learning']['contractSeed'])
        model = ActionValue('representation', teacher['state'])
        starts[arm] = {k: v.clone() for k, v in model.state_dict().items()}
        prediction = model(*x)
        bounds = exact.expand(len(features), -1, -1)
        loss = objective.loss_per_parent(prediction, bounds, arm).mean()
        optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=.001, weight_decay=.01)
        loss.backward()
        assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters() if p.requires_grad)
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.)
        optimizer.step()
        assert all(torch.equal(v, teacher['state'][k]) for k, v in model.teacher.state_dict().items())
        assert any(not torch.equal(v, starts[arm][k]) for k, v in model.state_dict().items() if not k.startswith('teacher.'))
        steps[arm] = float(loss.detach())
    assert all(torch.equal(v, starts['paired'][k]) for k, v in starts['absolute'].items())
    result = dict(passed=True, syntheticOnly=True, realOutcomeFits=False, newCorpusOpened=False,
                  objectiveArithmetic=True, censorIntervals=True, matchedInitialization=True,
                  frozenTeacher=True, actionPermutation=True, familyWeighting=True,
                  partialFitSealsRejected=4, trainingTestReads=0, partition=partition_contracts(),
                  model=base, developmentContexts=len(features), syntheticLosses=steps,
                  teacherSha256=sha(teacher_path), strengthEvidence=False)
    save(out / 'result.json', result)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    a = ap.parse_args()
    plan = read(a.plan)
    before = {p: sha(ROOT / p) for p in plan['hashes']}
    assert before == plan['hashes']
    result = contracts(plan, a.output)
    after = {p: sha(ROOT / p) for p in plan['hashes']}
    assert before == after
    # The initial result is incomplete until its immutable input audit is saved.
    # Only this worker owns this newly created output directory.
    result.update(draftSha256=sha(a.plan), inputHashesBefore=before, inputHashesAfter=after)
    (a.output / 'result.json').write_text(json.dumps(result, allow_nan=False) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
