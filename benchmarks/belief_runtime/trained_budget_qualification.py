"""Qualify portable inference of a fixed, already-closed trained budget model.

Uses only old fixtures assigned to fit by the original development split.
This is numerical execution parity, not a prediction or playing experiment.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import signal
import subprocess
import sys
import time
import traceback
import warnings

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from research.belief_runtime import InventoryMasks, PrivateInventory, ScoringDeadline
from research.belief_runtime_v2 import PlacementScorer as Baseline
from research.belief_runtime_budget import PlacementScorer as BudgetScorer, BudgetFeatures
from research.selfplay.inventory_decoder import InventoryConstraints
from research.selfplay.budget_belief import BudgetBelief as JointBelief, BudgetInputs
from research.selfplay.spatial_belief import SpatialBelief


class PlacementScorer(BudgetScorer):
    def score(self, *args, **kwargs):
        return super().score(*args, use_budget=True, **kwargs)


def log_prob(model, *args):
    return model.log_prob(*args, use_budget=True)


def sample(model, *args, **kwargs):
    return model.sample(*args, use_budget=True, **kwargs)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write('\n')


def copy_facts(facts):
    return PrivateInventory(bool(facts.side), int(facts.ply), int(facts.enemy_total), facts.captures)


def state(scorer):
    return {name: deepcopy(getattr(scorer, name)) for name in
            ('hidden', 'last', 'age', 'spatial', 'features', 'events')}


def same_state(a, b):
    return all(np.array_equal(a[k], b[k]) if isinstance(a[k], np.ndarray) else a[k] == b[k] for k in a)


class CountClock:
    def __init__(self, cutoff):
        self.calls, self.cutoff = 0, cutoff

    def __call__(self):
        self.calls += 1
        return float(self.calls >= self.cutoff)


def run(plan, output):
    setup()
    torch.manual_seed(plan['seed'])
    checkpoint = ROOT / plan['checkpoint']['path']
    assert sha(checkpoint) == plan['checkpoint']['sha256']
    payload = torch.load(checkpoint, map_location='cpu', weights_only=True)
    assert {k: payload[k] for k in ('arm', 'seed', 'epoch', 'modes')} == plan['checkpoint']['identity']
    assert payload['modes'] == dict(attention_enabled=False, use_budget=True)
    original = SpatialBelief(attention_enabled=False).eval()
    original.load_state_dict(payload['state'], strict=True)
    model = JointBelief().eval()
    omitted = set(payload['state']) - set(model.state_dict())
    assert omitted == set(plan['omittedDisabledParameters'])
    selected = {k: v for k, v in payload['state'].items() if k not in omitted}
    model.load_state_dict(selected, strict=True)
    weights = {k: v.detach().numpy().copy() for k, v in model.state_dict().items()}
    split = json.loads((ROOT / plan['dataIndex']).read_text())
    fit_ids = {r['id'] for r in split['games'] if r['split'] == 'fit'}
    assert all(r['game'] in fit_ids for r in plan['streams'])
    save(output / 'export.json', dict(checkpoint=plan['checkpoint'],
        omittedDisabledParameters=sorted(omitted), exportedKeys=sorted(weights),
        attentionEnabled=False, useBudget=True, selectionRule=plan['checkpointSelection']))
    with (output / 'trained-weights.npz').open('xb') as handle:
        np.savez(handle, **weights)
    portable = PlacementScorer.load(output / 'trained-weights.npz')
    assert (output / 'trained-weights.npz').stat().st_size <= plan['maxWeightBytes']
    subprocess.run([sys.executable, '-c',
        'import sys; from research.belief_runtime_budget import PlacementScorer; '
        'PlacementScorer.load(sys.argv[1]); assert "torch" not in sys.modules',
        str(output / 'trained-weights.npz')], cwd=ROOT, check=True, timeout=30)

    streams, contexts = [], []
    hidden_error = spatial_error = score_error = 0.
    decisions = observations = 0
    for row in plan['streams']:
        path = ROOT / row['path']
        assert sha(path) == row['sha256']
        with np.load(path, allow_pickle=False) as raw:
            data = {k: raw[k] for k in raw.files}
        features = torch.tensor(data['features'], dtype=torch.float32)[:, None]
        times = data['decisions']
        targets = data['targets']
        facts = facts_from_private(data, row['side'])
        with torch.no_grad():
            h, z = model.sequence(features)
            constraint = InventoryConstraints(features[times, 0], facts)
            reference_masks = constraint.masks(torch.from_numpy(targets))
            assert np.array_equal(reference_masks.numpy(), data['inventory_masks'])
            reference_scores = log_prob(model, h[times, 0], z[times, 0], torch.from_numpy(targets), constraint).numpy()
            original_h, original_z = original.sequence(features)
            assert torch.equal(h, original_h) and torch.equal(z, original_z)
            original_scores = log_prob(original, original_h[times, 0], original_z[times, 0],
                                       torch.from_numpy(targets), constraint).numpy()
            assert np.array_equal(reference_scores, original_scores)
        portable.reset()
        selected = {int(ply): index for index, ply in enumerate(times)}
        for ply, feature in enumerate(data['features']):
            portable.observe(feature)
            observations += 1
            hidden_error = max(hidden_error, float(np.max(np.abs(portable.hidden[0] - h[ply, 0].numpy()))))
            spatial_error = max(spatial_error, float(np.max(np.abs(portable.spatial - z[ply, 0].numpy()))))
            if ply not in selected:
                continue
            i = selected[ply]
            fact = copy_facts(facts[i])
            masks = InventoryMasks(feature, fact).masks(targets[i:i+1])
            assert np.array_equal(masks[0], reference_masks[i].numpy())
            observed = portable.score(targets[i:i+1], fact)[0]
            score_error = max(score_error, abs(float(observed) - float(reference_scores[i])))
            decisions += 1
            if i == len(times) // 2:
                contexts.append((deepcopy(portable), fact, features[ply, 0], h[ply, 0], z[ply, 0], facts[i]))
        streams.append(dict(game=row['game'], side=row['side'], observations=len(data['features']),
                            decisions=len(targets), allMasksEqual=True))

    # Distribution quality is deliberately not evaluated. The trained checkpoint
    # already failed its earlier study; this checks execution on fit fixtures only.
    sampler = torch.Generator().manual_seed(plan['seed'] + 1)
    batch_errors, performance, interruptions = [], [], 0
    feature_values = zero_controls = disabled_controls = 0
    for scorer, fact, feature, h, z, torch_fact in contexts:
        size = plan['candidateBatch']
        with torch.no_grad():
            constraints = InventoryConstraints(feature[None].expand(size, -1, -1, -1), [torch_fact]*size)
            values, generated_ll = sample(model, h[None].expand(size, -1), z[None].expand(size, -1, -1),
                                           constraints, generator=sampler)
            reference = log_prob(model, h[None].expand(size, -1), z[None].expand(size, -1, -1), values, constraints)
        tokens = values.numpy()
        score = scorer.score(tokens, fact)
        numpy_constraints = InventoryMasks(scorer.features, fact)
        portable_budget = BudgetFeatures(numpy_constraints)
        torch_budget = BudgetInputs(constraints)
        counts = np.zeros((len(tokens), 7), dtype=np.int64)
        for square in range(64):
            expected = torch_budget.before(square, torch.from_numpy(counts)).numpy()
            actual = portable_budget.before(square, counts)
            assert np.array_equal(actual, expected)
            feature_values += actual.size
            counts[np.arange(len(tokens)), numpy_constraints.indices[square, tokens[:, square]]] += (tokens[:, square] > 0) & numpy_constraints.hidden[square]
        # Disabled and zero-projection controls share the identical encoded state.
        original = Baseline({k:v for k,v in scorer.weights.items() if k != 'budget_projection.weight'})
        disabled = BudgetScorer(scorer.weights)
        zero = BudgetScorer(scorer.weights)
        zero.weights['budget_projection.weight'].fill(0)
        for control in (original, disabled, zero):
            for key, value in state(scorer).items():setattr(control, key, deepcopy(value))
        baseline = original.score(tokens, fact)
        assert np.array_equal(disabled.score(tokens, fact), baseline)
        assert np.array_equal(zero.score(tokens, fact, use_budget=True), baseline)
        disabled_controls += 1; zero_controls += 1
        error = float(np.max(np.abs(score - reference.numpy())))
        batch_errors.append(error)
        assert np.array_equal(InventoryMasks(scorer.features, fact).masks(tokens), constraints.masks(values).numpy())
        # A pool permutation or duplicate must not change any candidate score.
        reverse = scorer.score(tokens[::-1].copy(), fact)
        assert np.max(np.abs(reverse[::-1] - score)) <= plan['scoreTolerance']
        assert abs(scorer.score(tokens[:1], fact)[0] - score[0]) <= plan['scoreTolerance']
        for _ in range(plan['timingRepeats']):
            start = time.perf_counter()
            scorer.score(tokens, fact)
            performance.append(time.perf_counter() - start)
        before = state(scorer)
        for cutoff in (1, 32, 67, 100, 130):
            try:
                scorer.score(tokens, fact, deadline=1., clock=CountClock(cutoff))
            except ScoringDeadline:
                interruptions += 1
            else:
                raise AssertionError('Deadline did not interrupt score')
            assert same_state(before, state(scorer))
        for cutoff in (1, 2, 3, 4):
            try:
                scorer.observe(feature.numpy(), deadline=1., clock=CountClock(cutoff))
            except ScoringDeadline:
                interruptions += 1
            else:
                raise AssertionError('Deadline did not interrupt observation')
            assert same_state(before, state(scorer))
        invalid = tokens[:1].copy()
        invalid[0, np.flatnonzero(scorer.features[5].ravel())[0]] = 6
        try:
            scorer.score(invalid, fact)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid candidate admitted')
        try:
            scorer.score(tokens, PrivateInventory(fact.side, fact.ply+1, fact.enemy_total, fact.captures))
        except ValueError:
            pass
        else:
            raise AssertionError('Wrong history endpoint admitted')
        assert same_state(before, state(scorer))

    assert hidden_error <= plan['activationTolerance']
    assert spatial_error <= plan['activationTolerance']
    assert max(score_error, *batch_errors) <= plan['scoreTolerance']
    p95 = float(np.quantile(performance, .95))
    assert p95 <= plan['latencyP95Seconds']
    return dict(passed=True, observations=observations, decisions=decisions, streams=streams,
        contexts=len(contexts), candidateBatch=plan['candidateBatch'],
        maxHiddenError=hidden_error, maxSpatialError=spatial_error,
        maxSingleScoreError=score_error, maxBatchScoreError=max(batch_errors),
        masksExactlyEqual=True, candidatePermutationAndDuplicateParity=True,
        interruptionCases=interruptions, interruptionsAtomic=True,
        malformedCandidateRejected=True, endpointMismatchRejected=True, torchFreeImport=True,
        scoreBatchP95Seconds=p95, scoreBatchMaximumSeconds=max(performance),
        weightBytes=(output / 'trained-weights.npz').stat().st_size,
        weightsSha256=sha(output / 'trained-weights.npz'),
        trainedWeightsUsed=True, validationOrTestDataUsed=False, botIntegration=False,
        originalTorchExportParity=True, fitFixturesOnly=True, checkpoint=plan['checkpoint'],
        fullHistoryCertification=False, strengthClaim=False,
        budgetFeatureValuesCompared=feature_values, allBudgetFeaturesExactlyEqual=True,
        defaultOffExactControls=disabled_controls, zeroProjectionExactControls=zero_controls)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    def timeout(*_):
        raise TimeoutError('Portable belief qualification wall limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    started = time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            save(output / 'protocol.json', plan)
            save(output / 'environment.json', dict(python=sys.version, platform=platform.platform(),
                numpy=np.__version__, torch=torch.__version__, device='cpu', threads=1))
            review = run(plan, output)
            for name, digest in plan['hashes'].items():
                assert sha(ROOT / name) == digest, name
            review.update(checkedAt=datetime.now(timezone.utc).isoformat(), seconds=time.monotonic()-started,
                          sourcePins=len(plan['hashes']))
            save(output / 'review.json', review)
            print(json.dumps({k:v for k,v in review.items() if k != 'streams'}, indent=2))
    except BaseException as exc:
        save(output / 'failure.json', dict(error=repr(exc), traceback=traceback.format_exc(), seconds=time.monotonic()-started))
        raise


if __name__ == '__main__':
    warnings.simplefilter('error', RuntimeWarning)
    main()
