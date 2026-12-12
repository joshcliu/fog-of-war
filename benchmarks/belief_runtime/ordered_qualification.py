"""Portable two-order scorer qualification on consumed training fixtures."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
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
from benchmarks.belief_runtime.budget_qualification import sha, save, copy_facts, state, same_state, CountClock
from research.belief_runtime import ScoringDeadline, PrivateInventory
from research.belief_runtime_budget import BudgetFeatures, PlacementScorer as Baseline
from research.belief_runtime_ordered import OrderedMasks, PlacementScorer, FORWARD, REVERSE
from research.selfplay.ordered_belief import OrderedBudgetBelief
from research.selfplay.ordered_inventory import OrderedInventory


def run(plan, output):
    setup()
    torch.manual_seed(plan['seed'])
    model = OrderedBudgetBelief().eval()
    weights = {k: v.detach().numpy().copy() for k, v in model.state_dict().items()}
    with (output / 'synthetic-weights.npz').open('xb') as handle:
        np.savez(handle, **weights)
    scorer = PlacementScorer.load(output / 'synthetic-weights.npz')
    assert (output / 'synthetic-weights.npz').stat().st_size <= plan['maxWeightBytes']
    subprocess.run([sys.executable, '-c',
        'import sys; from research.belief_runtime_ordered import PlacementScorer; '
        'PlacementScorer.load(sys.argv[1]); assert "torch" not in sys.modules',
        str(output / 'synthetic-weights.npz')], cwd=ROOT, check=True, timeout=30)
    errors = {'hidden': 0., 'spatial': 0., 'single': 0., 'batch': 0.}
    observations = decisions = mask_values = budget_values = interruptions = 0
    contexts = []
    for row in plan['streams']:
        with np.load(ROOT / row['path'], allow_pickle=False) as source:
            data = {k: source[k] for k in source.files}
        features = torch.tensor(data['features'], dtype=torch.float32)
        targets = torch.from_numpy(data['targets'])
        facts = facts_from_private(data, row['side'])
        times = data['decisions']
        with torch.no_grad():
            h, z = model.sequence(features[:, None])
            scores, masks = [], []
            for order in (FORWARD, REVERSE):
                constraints = OrderedInventory(features[times], facts, order)
                scores.append(model.log_prob(h[times, 0], z[times, 0], targets, constraints).numpy())
                masks.append(constraints.masks(targets).numpy())
        scorer.reset()
        selected = {int(ply): i for i, ply in enumerate(times)}
        for ply, feature in enumerate(data['features']):
            scorer.observe(feature)
            observations += 1
            errors['hidden'] = max(errors['hidden'], float(np.abs(scorer.hidden[0] - h[ply, 0].numpy()).max()))
            errors['spatial'] = max(errors['spatial'], float(np.abs(scorer.spatial - z[ply, 0].numpy()).max()))
            if ply not in selected:
                continue
            i = selected[ply]
            tokens = data['targets'][i:i+1]
            fact = copy_facts(facts[i])
            components = []
            for j, order in enumerate((FORWARD, REVERSE)):
                actual_masks = OrderedMasks(feature, fact, order).masks(tokens)
                assert np.array_equal(actual_masks[0], masks[j][i])
                mask_values += actual_masks.size
                observed = scorer.score_ordered(tokens, fact, order=order)[0]
                components.append(observed)
                errors['single'] = max(errors['single'], abs(float(observed) - float(scores[j][i])))
            mixture = scorer.score_mixture(tokens, fact)[0]
            expected = float(np.logaddexp(scores[0][i], scores[1][i]) - np.log(2.))
            errors['single'] = max(errors['single'], abs(mixture - expected))
            assert mixture == np.logaddexp(*components) - np.log(2.)
            decisions += 1
            if i == len(times) // 2:
                contexts.append((deepcopy(scorer), fact, features[ply], h[ply, 0], z[ply, 0], facts[i]))

    generator = torch.Generator().manual_seed(plan['seed'] + 1)
    timings = []
    for scorer, fact, feature, h, z, torch_fact in contexts:
        size = plan['candidateBatch']
        f = feature[None].expand(size, -1, -1, -1)
        hh, zz = h[None].expand(size, -1), z[None].expand(size, -1, -1)
        with torch.no_grad():
            values, expected, directions = model.sample_mixture(hh, zz, f, [torch_fact]*size, generator=generator)
        tokens = values.numpy()
        actual = scorer.score_mixture(tokens, fact)
        errors['batch'] = max(errors['batch'], float(np.abs(actual - expected.numpy()).max()))
        for order in (FORWARD, REVERSE):
            portable_masks = OrderedMasks(scorer.features, fact, order)
            reference = OrderedInventory(f, [torch_fact]*size, order)
            np_masks = portable_masks.masks(tokens)
            assert np.array_equal(np_masks, reference.masks(values).numpy())
            mask_values += np_masks.size
            budget = BudgetFeatures(portable_masks)
            counts = np.zeros((size, 7), dtype=np.int64)
            for step, square in enumerate(order):
                actual_features = budget.before(square, counts)
                assert np.array_equal(actual_features, reference.budget_before(step, torch.from_numpy(counts)).numpy())
                budget_values += actual_features.size
                counts[np.arange(size), portable_masks.indices[square, tokens[:, square]]] += (tokens[:, square] > 0) & portable_masks.hidden[square]
        # Preserve both inherited modes and exact forward ordered parity.
        base = Baseline(scorer.weights)
        for key, value in state(scorer).items():
            setattr(base, key, deepcopy(value))
        for enabled in (False, True):
            assert np.array_equal(scorer.score(tokens, fact, use_budget=enabled), base.score(tokens, fact, use_budget=enabled))
            assert np.array_equal(scorer.score_ordered(tokens, fact, order=FORWARD, use_budget=enabled), base.score(tokens, fact, use_budget=enabled))
        assert np.max(np.abs(scorer.score_mixture(tokens[::-1].copy(), fact)[::-1] - actual)) <= plan['scoreTolerance']
        assert abs(scorer.score_mixture(tokens[:1], fact)[0] - actual[0]) <= plan['scoreTolerance']
        for _ in range(plan['timingRepeats']):
            started = time.perf_counter()
            scorer.score_mixture(tokens, fact)
            timings.append(time.perf_counter() - started)
        before = state(scorer)
        for cutoff in (1, 32, 65, 100, 131, 132, 160, 220, 262, 263):
            try:
                scorer.score_mixture(tokens, fact, deadline=1., clock=CountClock(cutoff))
            except ScoringDeadline:
                interruptions += 1
            else:
                raise AssertionError('Mixture published across deadline')
            assert same_state(before, state(scorer))
        invalid = tokens[:1].copy()
        invalid[0, np.flatnonzero(scorer.features[5].ravel())[0]] = 6
        bad_calls = [lambda: scorer.score_mixture(invalid, fact),
                     lambda: scorer.score_mixture(tokens, PrivateInventory(fact.side, fact.ply+1, fact.enemy_total, fact.captures)),
                     lambda: scorer.score_ordered(tokens, fact, order=(0,)*64)]
        for call in bad_calls:
            try:
                call()
            except ValueError:
                pass
            else:
                raise AssertionError('Invalid input accepted')
            assert same_state(before, state(scorer))
    assert max(errors['hidden'], errors['spatial']) <= plan['activationTolerance']
    assert max(errors['single'], errors['batch']) <= plan['scoreTolerance']
    p95 = float(np.quantile(timings, .95))
    assert p95 <= plan['latencyP95Seconds']
    return dict(passed=True, observations=observations, decisions=decisions,
        contexts=len(contexts), candidateBatch=plan['candidateBatch'], errors=errors,
        masksExactlyEqual=True, maskValuesCompared=mask_values,
        budgetFeaturesExactlyEqual=True, budgetValuesCompared=budget_values,
        defaultOffAndForwardExact=True, rootPermutationAndDuplicateParity=True,
        interruptionsAtomic=True, interruptionCases=interruptions,
        invalidInputCases=3*len(contexts), torchFreeImport=True,
        encodedEndpointMixtureP95Seconds=p95, maximumSeconds=max(timings),
        weightBytes=(output/'synthetic-weights.npz').stat().st_size,
        weightsSha256=sha(output/'synthetic-weights.npz'),
        trainedWeightsUsed=False, validationOrTestDataUsed=False,
        botIntegration=False, strengthClaim=False, fullHistoryCertification=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    output = ROOT / plan['output']
    output.mkdir(exist_ok=False)
    def timeout(*_):
        raise TimeoutError('Ordered portable qualification wall limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(plan['wallSeconds'])
    started = time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name
            save(output/'protocol.json', plan)
            save(output/'environment.json', dict(python=sys.version, platform=platform.platform(),
                numpy=np.__version__, torch=torch.__version__, device='cpu', threads=1))
            review = run(plan, output)
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name
            review.update(checkedAt=datetime.now(timezone.utc).isoformat(),
                seconds=time.monotonic()-started, sourcePins=len(plan['hashes']))
            save(output/'review.json', review)
            print(json.dumps(review, indent=2))
    except BaseException as exc:
        save(output/'failure.json', dict(error=repr(exc), traceback=traceback.format_exc(),
             seconds=time.monotonic()-started))
        raise


if __name__ == '__main__':
    warnings.simplefilter('error', RuntimeWarning)
    main()
