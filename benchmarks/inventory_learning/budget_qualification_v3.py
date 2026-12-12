"""Qualify prefix-only budget conditioning, not predictive accuracy or strength."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import platform
import resource
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_decoder_contracts import tiny_case
from research.selfplay.budget_belief import BudgetBelief, BudgetInputs
from research.selfplay.inventory_decoder import InventoryConstraints, ProposalDeadline, log_prob, sample
from research.selfplay.inventory_feasibility import analyze_placement
from research.selfplay.joint_belief import JointBelief


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def independent_features(feature, fact, target):
    """Scalar reconstruction from raw private planes/ledger and past tokens.

    Does not call BudgetInputs, InventoryConstraints, advance or suffix helpers.
    Labels at/after the current square are deliberately never read.
    """
    flat = np.asarray(feature).reshape(23, 64)
    hidden = ~flat[12].astype(bool)
    known = [next((j+1 for j in range(6) if flat[6+j, i]), 0) for i in range(64)]
    base = [0]*7
    def category(token, color):
        return (0, 0, 1, 2+color, 4, 5, 6)[token]
    for piece, color in fact.captures:
        base[category('pnbrqk'.index(piece)+1, color ^ int(not fact.side))] += 1
    for i, token in enumerate(known):
        if token:
            base[category(token, (i//8+i%8)%2)] += 1
    forbidden, mandatory = set(), set()
    for i in np.flatnonzero(flat[0]):
        rank, file = divmod(int(i), 8)
        forward = int(i)+8
        if hidden[forward]:
            mandatory.add(forward)
        if rank == 1 and not hidden[forward] and not known[forward] and not flat[:6, forward].any() and hidden[int(i)+16]:
            mandatory.add(int(i)+16)
        for offset in (-1, 1):
            if 0 <= file+offset < 8 and hidden[forward+offset]:
                forbidden.add(forward+offset)
    lower = [max(0, 8-fact.enemy_moves//5), 2, 1, 1, 2, 1, 1]
    upper = [8, 16, 16, 16, 16, 16, 1]
    total = fact.enemy_total - sum(v > 0 for v in known)
    counts, rows = [0]*7, []
    subsets = ((0,), (1,), (2,), (0,1), (0,2), (1,2), (0,1,2))
    for i in range(64):
        combined = [b+c for b, c in zip(base, counts)]
        available = [j for j in range(i, 64) if hidden[j] and j not in forbidden]
        must = [j for j in range(i, 64) if j in mandatory]
        def accepts(j, subset):
            allowed = (0 < j//8 < 7, (j//8+j%8)%2 == 0, (j//8+j%8)%2 == 1)
            return any(allowed[k] for k in subset)
        cap = [sum(accepts(j, subset) for j in available) for subset in subsets]
        mcap = [sum(accepts(j, subset) for j in must) for subset in subsets]
        rows.append([max(0, a-b)/16 for a,b in zip(lower, combined)]
                    + [(a-b)/16 for a,b in zip(upper, combined)]
                    + [(total-sum(counts))/16] + [x/64 for x in cap+mcap] + [len(must)/64])
        if hidden[i] and target[i] > 0:
            counts[category(int(target[i]), (i//8+i%8)%2)] += 1
    return np.asarray(rows, dtype=np.float32)


class CountClock:
    def __init__(self, cutoff):
        self.calls, self.cutoff = 0, cutoff
    def __call__(self):
        self.calls += 1
        return float(self.calls >= self.cutoff)


def synthetic(model, seed, tolerance):
    f, fact, original = tiny_case([36, 58, 62], True, 100)
    endpoints = []
    for values in itertools.product(range(7), repeat=3):
        target = original.clone()
        target[[36, 58, 62]] = torch.tensor(values)
        if any(target[i] == 1 for i in list(range(8))+list(range(56, 64))):
            continue
        if not analyze_placement(target.tolist(), fact)['reasons']:
            endpoints.append(target)
    targets = torch.stack(endpoints)
    c = InventoryConstraints(f.expand(len(targets), -1, -1, -1), [fact]*len(targets))
    h, z = model.sequence(f[None])
    h, z = h[-1].expand(len(targets), -1), z[-1].expand(len(targets), -1, -1)
    probabilities = {}
    for enabled in (False, True):
        value = model.log_prob(h, z, targets, c, use_budget=enabled).exp().sum()
        assert abs(float(value.detach())-1) <= tolerance
        probabilities[str(enabled)] = float(value.detach())
    # Gradients, not optimization/selection. No checkpoint is trained here.
    model.zero_grad(set_to_none=True)
    loss = -model.log_prob(h[:1], z[:1], targets[:1], InventoryConstraints(f, [fact]), use_budget=True).mean()
    loss.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in model.parameters())
    norm = float(model.budget_projection.weight.grad.norm())
    assert norm > 0
    model.zero_grad(set_to_none=True)
    # With all eight pawns visible, changing the promotion allowance must NOT
    # change the features. The V1 test incorrectly expected a response there.
    with torch.no_grad():
        early = InventoryConstraints(f, [type(fact)(fact.side, 0, fact.enemy_total, fact.captures)])
        late = InventoryConstraints(f, [fact])
        assert torch.equal(BudgetInputs(early).teacher(targets[:1]),
                           BudgetInputs(late).teacher(targets[:1]))
        f2, fact2, target2 = tiny_case([48, 49, 27], True, 100)
        h2, z2 = model.sequence(f2[None])
        early2 = InventoryConstraints(f2, [type(fact2)(fact2.side, 0, fact2.enemy_total, fact2.captures)])
        late2 = InventoryConstraints(f2, [fact2])
        assert not torch.equal(BudgetInputs(early2).teacher(target2[None]),
                               BudgetInputs(late2).teacher(target2[None]))
        a = model.teacher_logits(h2[-1], z2[-1], target2[None], constraints=early2, use_budget=True)
        b = model.teacher_logits(h2[-1], z2[-1], target2[None], constraints=late2, use_budget=True)
        response = float((a-b).abs().max())
        assert response > tolerance
    return dict(endpoints=len(targets), probabilitySums=probabilities, finiteGradients=True,
                budgetGradientNorm=norm, privateBudgetLogitResponse=response, optimizerSteps=0)


def run(plan, output):
    setup()
    torch.manual_seed(plan['seed'])
    model = BudgetBelief().eval()
    torch.manual_seed(plan['seed'])
    baseline = JointBelief().eval()
    assert all(torch.equal(v, model.state_dict()[k]) for k,v in baseline.state_dict().items())
    zero = deepcopy(model)
    with torch.no_grad():
        zero.budget_projection.weight.zero_()
    synthetic_report = synthetic(model, plan['seed'], plan['tolerance'])
    save(output/'preflight.json', synthetic_report)
    decisions, prefixes, generated, interruptions, causal = 0, 0, 0, 0, 0
    max_likelihood_error, max_logit_error = 0., 0.
    artifacts, times = {}, []
    generator = torch.Generator().manual_seed(plan['seed']+1)
    for index, row in enumerate(plan['streams']):
        assert sha(ROOT/row['path']) == row['sha256']
        with np.load(ROOT/row['path'], allow_pickle=False) as data:
            private = {k:data[k] for k in data.files}
        features = torch.tensor(private['features'], dtype=torch.float32)[:, None]
        steps = private['decisions']
        targets = torch.tensor(private['targets'], dtype=torch.long)
        facts = facts_from_private(private, row['side'])
        with torch.no_grad():
            h, z = model.sequence(features)
            c = InventoryConstraints(features[steps, 0], facts)
            budgets = BudgetInputs(c)
            teacher = budgets.teacher(targets)
            oracle = np.stack([independent_features(private['features'][ply], fact, target)
                               for ply, fact, target in zip(steps, facts, private['targets'])])
            assert np.array_equal(teacher.numpy(), oracle)
            counts = torch.zeros_like(c.base)
            for square in range(64):
                assert torch.equal(budgets.before(square, counts), teacher[:, square])
                counts = c.advance(counts, square, targets[:, square])
            assert np.array_equal(c.masks(targets).numpy(), private['inventory_masks'])
            disabled = model.teacher_logits(h[steps, 0], z[steps, 0], targets)
            original = baseline.teacher_logits(h[steps, 0], z[steps, 0], targets)
            assert torch.equal(disabled, original)
            zeroed = zero.teacher_logits(h[steps, 0], z[steps, 0], targets, constraints=c, use_budget=True)
            assert torch.equal(disabled, zeroed)
            enabled = model.teacher_logits(h[steps, 0], z[steps, 0], targets, constraints=c, use_budget=True)
            for boundary in plan['causalBoundaries']:
                changed = targets.clone()
                changed[:, boundary:] = (changed[:, boundary:]+1) % 7
                after_features = budgets.teacher(changed)
                assert torch.equal(after_features[:, :boundary+1], teacher[:, :boundary+1])
                after = model.teacher_logits(h[steps, 0], z[steps, 0], changed, constraints=c, use_budget=True)
                error = float((after[:, :boundary+1]-enabled[:, :boundary+1]).abs().max())
                max_logit_error = max(error, max_logit_error)
                assert error <= plan['tolerance']
                causal += len(targets)
            decisions += len(targets)
            prefixes += len(targets)*64
            middle = len(steps)//2
            ply = int(steps[middle]); size = plan['drawsPerStream']
            many = InventoryConstraints(features[ply].expand(size, -1, -1, -1), [facts[middle]]*size)
            hh, zz = h[ply].expand(size, -1), z[ply].expand(size, -1, -1)
            before = generator.get_state()
            expected, expected_ll = sample(baseline, hh, zz, many, generator=generator)
            for candidate, enabled_flag in ((model, False), (zero, True)):
                generator.set_state(before)
                actual, actual_ll = candidate.sample(hh, zz, many, generator=generator, use_budget=enabled_flag)
                assert torch.equal(actual, expected) and torch.equal(actual_ll, expected_ll)
            start = time.perf_counter()
            chosen, ll = model.sample(hh, zz, many, generator=generator, use_budget=True)
            times.append(time.perf_counter()-start)
            replay = model.log_prob(hh, zz, chosen, many, use_budget=True)
            error = float((replay-ll).abs().max())
            max_likelihood_error = max(max_likelihood_error, error)
            assert error <= plan['scoreTolerance']
            sample_features = BudgetInputs(many).teacher(chosen).numpy()
            for token, values in zip(chosen.numpy(), sample_features):
                oracle = independent_features(private['features'][ply], facts[middle], token)
                assert np.array_equal(values, oracle)
            for cutoff in (1, 33, 66):
                result = 'previous-complete-policy'
                try:
                    result = model.sample(hh, zz, many, use_budget=True, deadline=1., clock=CountClock(cutoff))
                except ProposalDeadline:
                    interruptions += 1
                else:
                    raise AssertionError('Deadline returned a partial/late proposal batch')
                assert result == 'previous-complete-policy'
            generated += len(chosen)
            artifacts[str(index)+'-tokens'] = chosen.numpy()
            artifacts[str(index)+'-features'] = sample_features
            artifacts[str(index)+'-likelihood'] = ll.numpy()
        save(output/f'stream-{index:02d}.json', dict(game=row['game'], side=row['side'],
             decisions=len(targets), passed=True, selectedPly=ply, draws=size))
    assert decisions == plan['expectedDecisions']
    with (output/'proposals.npz').open('xb') as f:
        np.savez_compressed(f, **artifacts)
    return dict(passed=True, synthetic=synthetic_report, streams=len(plan['streams']), decisions=decisions,
                independentPrefixComparisons=prefixes, causalComparisons=causal,
                generatedProposals=generated, defaultOffExactParity=True, zeroProjectionExactParity=True,
                maxCausalLogitError=max_logit_error, maxSampleTeacherLikelihoodError=max_likelihood_error,
                completeProposalDeadlineChecks=interruptions, allGeneratedInventoryValid=True,
                generationP95Seconds=float(np.quantile(times, .95)),
                generationMaximumSeconds=max(times), timingsInformational=True,
                savedProposalsSha256=sha(output/'proposals.npz'),
                trainedWeightsUsed=False, heldoutDataUsed=False, optimizerSteps=0,
                botIntegration=False, fullHistoryCertification=False, strengthClaim=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    plan = json.loads(parser.parse_args().plan.read_text())
    output = ROOT/plan['output']; output.mkdir(exist_ok=False)
    def timeout(*_):
        raise TimeoutError('Budget-feature qualification wall limit')
    signal.signal(signal.SIGALRM, timeout); signal.alarm(plan['wallSeconds'])
    started = time.monotonic()
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name
            save(output/'protocol.json', plan)
            save(output/'environment.json', dict(python=sys.version, torch=torch.__version__,
                 numpy=np.__version__, platform=platform.platform(), device='cpu', threads=1))
            result = run(plan, output)
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            rss_bytes = int(rss if sys.platform == 'darwin' else rss*1024)
            assert rss_bytes <= plan['resources']['maxRssBytes']
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name
            result.update(seconds=time.monotonic()-started, peakRssBytes=rss_bytes,
                          completedAt=datetime.now(timezone.utc).isoformat())
            save(output/'review.json', result)
            print(json.dumps(result), flush=True)
    except BaseException as error:
        save(output/'failure.json', dict(error=repr(error), traceback=traceback.format_exc()))
        raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()
