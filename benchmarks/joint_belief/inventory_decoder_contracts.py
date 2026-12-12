"""Independent exhaustive completion oracles before real proposal evaluation."""
import argparse
from functools import lru_cache
import itertools
from pathlib import Path
import random
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.learning_data import read, save, sha
from research.selfplay.inventory_decoder import (
    SUBSETS, InventoryConstraints, ProposalDeadline, completion_possible, log_prob, sample)
from research.selfplay.inventory_feasibility import InventoryFacts, analyze_placement
from research.selfplay.joint_belief import JointBelief


def oracle(slots, need, flexible, remaining):
    @lru_cache(None)
    def visit(index, p, b0, b1, f, left):
        if index == len(slots):
            return not (p or b0 or b1 or f or left)
        if left < 0 or left > len(slots)-index:
            return False
        color, pawn, mandatory = slots[index]
        if not mandatory and visit(index+1, p, b0, b1, f, left):
            return True
        if left:
            if visit(index+1, p, b0, b1, max(0, f-1), left-1):
                return True
            if pawn and p and visit(index+1, p-1, b0, b1, f, left-1):
                return True
            if color == 0 and b0 and visit(index+1, p, b0-1, b1, f, left-1):
                return True
            if color == 1 and b1 and visit(index+1, p, b0, b1-1, f, left-1):
                return True
        return False
    return visit(0, *need, flexible, remaining)


def matching_contracts(seed):
    rng = random.Random(seed)
    cases = []
    for _ in range(2048):
        slots = tuple((rng.randrange(2), rng.randrange(2), rng.randrange(2))
                      for _ in range(rng.randrange(7)))
        need = tuple(rng.randrange(4) for _ in range(3))
        flexible = rng.randrange(4); remaining = rng.randrange(8)
        cap = []; mandatory_cap = []
        for subset in SUBSETS:
            accepts = [bool(subset[0] and p or subset[1] and c == 0 or subset[2] and c == 1)
                       for c, p, m in slots]
            cap.append(sum(accepts))
            mandatory_cap.append(sum(a and s[2] for a, s in zip(accepts, slots)))
        cases.append((slots, need, flexible, remaining, cap, mandatory_cap))
    actual = completion_possible(torch.tensor([c[1] for c in cases]), torch.tensor([c[2] for c in cases]),
        torch.tensor([c[3] for c in cases]), torch.tensor([c[4] for c in cases]),
        torch.tensor([c[5] for c in cases]), torch.tensor([sum(s[2] for s in c[0]) for c in cases])).tolist()
    expected = [oracle(c[0], c[1], c[2], c[3]) for c in cases]
    assert actual == expected, [(c, a, b) for c, a, b in zip(cases, actual, expected) if a != b][:2]
    return dict(cases=len(cases), feasible=sum(expected))


def tiny_case(hidden, side, ply):
    labels = torch.zeros(64, dtype=torch.long)
    labels[48:56] = 1
    labels[[56, 62]] = 2; labels[[58, 61]] = 3
    labels[[57, 60]] = 4; labels[59] = 5; labels[63] = 6
    features = torch.zeros((1, 23, 8, 8)); flat = features.flatten(2)
    flat[0, 12] = 1; flat[0, 5, 4] = 1
    for square, piece in enumerate(labels):
        if square in hidden:
            flat[0, 12, square] = 0
        elif piece:
            flat[0, 5+int(piece), square] = 1
    facts = InventoryFacts(side, ply, 16, ())
    return features, facts, labels


def prefix_contracts():
    cases = 0; prefixes = 0; completions = 0
    for hidden in ((58, 62, 36), (48, 49, 27), (58, 61, 28), (57, 59, 20)):
        hidden = sorted(hidden)
        for side in (True, False):
            for ply in (0, 24, 100):
                features, facts, labels = tiny_case(hidden, side, ply)
                valid = []
                for values in itertools.product(range(7), repeat=3):
                    target = labels.clone(); target[hidden] = torch.tensor(values)
                    if any(target[i] == 1 for i in list(range(8)) + list(range(56, 64))):
                        continue
                    if not analyze_placement(target.tolist(), facts)['reasons']:
                        valid.append(values)
                assert valid
                for index, square in enumerate(hidden):
                    choices = list(itertools.product(range(7), repeat=index))
                    constraints = InventoryConstraints(features.expand(len(choices), -1, -1, -1), [facts]*len(choices))
                    counts = torch.zeros_like(constraints.base)
                    for j in range(index):
                        counts = constraints.advance(counts, hidden[j], torch.tensor([c[j] for c in choices]))
                    # Invalid prefixes can already exceed pawn/king quotas; no
                    # later token may restore them by deleting an assigned piece.
                    actual = constraints.allowed(square, counts).tolist()
                    expected = [[any(v[:index+1] == c+(token,) for v in valid) for token in range(7)]
                                for c in choices]
                    assert actual == expected, (hidden, side, ply, index)
                    prefixes += len(choices)
                cases += 1; completions += len(valid)
    return dict(boards=cases, prefixes=prefixes, completePlacements=completions)


def probability_and_deadline(seed):
    torch.manual_seed(seed)
    model = JointBelief().eval()
    features, facts, labels = tiny_case([36, 58, 62], True, 100)
    prefix = features[None]
    with torch.no_grad():
        h, z = model.sequence(prefix)
        count = 64
        constraint = InventoryConstraints(features.expand(count, -1, -1, -1), [facts]*count)
        differences = []
        for conditioned in (False, True):
            tokens, logs = sample(model, h[-1].expand(count, -1), z[-1].expand(count, -1, -1), constraint,
                                  conditioned=conditioned, generator=torch.Generator().manual_seed(seed))
            expected = log_prob(model, h[-1].expand(count, -1), z[-1].expand(count, -1, -1), tokens, constraint,
                                conditioned=conditioned)
            torch.testing.assert_close(logs, expected, rtol=2e-5, atol=2e-5)
            assert torch.isfinite(expected).all()
            differences.append(float((logs-expected).abs().max()))
        # Exact probability normalization on every feasible tiny endpoint.
        endpoints = []
        for values in itertools.product(range(7), repeat=3):
            target = labels.clone(); target[[36, 58, 62]] = torch.tensor(values)
            if any(target[i] == 1 for i in list(range(8)) + list(range(56, 64))):
                continue
            if not analyze_placement(target.tolist(), facts)['reasons']:
                endpoints.append(target)
        for conditioned in (False, True):
            n = len(endpoints)
            constraints = InventoryConstraints(features.expand(n, -1, -1, -1), [facts]*n)
            probability = log_prob(model, h[-1].expand(n, -1), z[-1].expand(n, -1, -1),
                                   torch.stack(endpoints), constraints, conditioned=conditioned).exp().sum()
            assert abs(float(probability)-1) < 1e-5
        deadline_checks = 0
        for expire_call in (1, 6, 66):
            calls = [0]; completed = 'already-completed-decision'
            def clock():
                calls[0] += 1
                return 2 if calls[0] >= expire_call else 0
            try:
                completed = sample(model, h[-1].expand(count, -1), z[-1].expand(count, -1, -1),
                                   constraint, deadline=1, clock=clock)
            except ProposalDeadline:
                deadline_checks += 1
            else:
                raise AssertionError('Accepted incomplete/late batch')
            assert completed == 'already-completed-decision'
    return dict(sampleTeacherMaximumDifference=max(differences), deadlineChecks=deadline_checks,
                exhaustiveProbabilityNormalization=True)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    out = ROOT / plan['output']; out.mkdir(exist_ok=False)
    started = time.monotonic()
    def expired(*_): raise TimeoutError('Contract wall limit')
    signal.signal(signal.SIGALRM, expired); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            setup()
            for name, value in plan['hashes'].items(): assert sha(ROOT/name) == value, name
            matching = matching_contracts(plan['seed'])
            save(out/'matching.json', matching)
            prefixes = prefix_contracts(); save(out/'prefixes.json', prefixes)
            probabilities = probability_and_deadline(plan['seed'])
            for name, value in plan['hashes'].items(): assert sha(ROOT/name) == value, name
            save(out/'review.json', dict(passed=True, matching=matching, prefixes=prefixes,
                probabilities=probabilities, seconds=time.monotonic()-started,
                realReplayOpened=False, trainedModelOpened=False, strengthEvidence=False))
    except BaseException as exc:
        save(out/'failure.json', dict(error=repr(exc), traceback=traceback.format_exc())); raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()
