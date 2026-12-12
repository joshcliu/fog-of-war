"""Distinct-root stratification diagnostic; never changes a production bot.

Sampling is uniform without replacement within each score stratum. Every root
carries its stratum's reference mass divided by that stratum's sample count.
This is a scalar-estimator contract, not a proof about sampled CFR games.
"""
import argparse
from itertools import combinations, product
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_danger_sampling.probe import proposal, case_probe


def partition(values):
    assert values and all(math.isfinite(v) for v in values)
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    count = min(4, len(order))
    groups = [[] for _ in range(count)]
    for rank, index in enumerate(order): groups[rank * count // len(order)].append(index)
    assert all(groups) and sorted(i for g in groups for i in g) == list(range(len(values)))
    return groups


def allocate(groups, masses, draws):
    capacities = [len(g) for g in groups]
    k = min(draws, sum(capacities))
    assert len(groups) <= k and len(masses) == len(groups)
    assert all(math.isfinite(x) and x > 0 for x in masses)
    ideal = [k * x / sum(masses) for x in masses]
    counts = [min(n, max(1, math.floor(x))) for n, x in zip(capacities, ideal)]
    while sum(counts) < k:
        i = max((i for i in range(len(groups)) if counts[i] < capacities[i]),
                key=lambda i: (ideal[i] - counts[i], -i))
        counts[i] += 1
    while sum(counts) > k:
        i = max((i for i in range(len(groups)) if counts[i] > 1),
                key=lambda i: (counts[i] - ideal[i], -i))
        counts[i] -= 1
    assert sum(counts) == k and all(1 <= k <= n for k, n in zip(counts, capacities))
    return counts


def design(scores, draws, weighted):
    groups = partition(scores); q = proposal(scores)
    mass = [sum(q[i] for i in g) if weighted else len(g) / len(scores) for g in groups]
    return groups, allocate(groups, mass, draws)


def sample(groups, counts, rng):
    size = sum(map(len, groups)); result = []
    for group, count in zip(groups, counts):
        result += [(i, len(group) / (size * count)) for i in rng.sample(group, count)]
    assert len({i for i, _ in result}) == len(result)
    assert abs(sum(w for _, w in result) - 1) < 1e-12
    return result


def variance(values, groups, counts):
    size = len(values)
    return sum((len(g) / size)**2 * (1 - count / len(g)) *
               statistics.variance(values[i] for i in g) / count
               for g, count in zip(groups, counts) if len(g) > 1)


def uniform_variance(values, draws):
    n = len(values); k = min(draws, n)
    return (1 - k/n) * statistics.variance(values) / k if n > 1 else 0.


def contracts(seed):
    rng = random.Random(seed)
    for size in (1, 2, 3, 4, 5, 17, 31, 32, 33, 65, 128, 256, 513):
        for scores in ([0.] * size, [rng.uniform(-1, 1) for _ in range(size)]):
            for weighted in (False, True):
                groups, counts = design(scores, 32, weighted)
                draws = sample(groups, counts, rng)
                assert len(draws) == min(32, size)
                if size <= 32:
                    assert sorted(i for i, _ in draws) == list(range(size))
                    assert variance([i % 2 for i in range(size)], groups, counts) == 0
    # Exhaustive enumeration verifies the expectation and variance, not just a
    # statistical test that could pass by luck. Include unequal stratum sizes.
    witnesses = 0
    for groups, counts in (([[0, 1], [2, 3, 4], [5, 6, 7]], [1, 2, 1]),
                            ([[0], [1, 2], [3, 4], [5, 6, 7]], [1, 1, 2, 1])):
        values = [0., 1., -.5, 2., 0., -.7, .2, 1.]
        estimates = []
        for selections in product(*(list(combinations(g, k)) for g, k in zip(groups, counts))):
            estimates.append(sum(len(g)/len(values) * sum(values[i] for i in take)/len(take)
                                 for g, take in zip(groups, selections)))
        assert abs(statistics.mean(estimates) - statistics.mean(values)) < 1e-12
        assert abs(statistics.pvariance(estimates) - variance(values, groups, counts)) < 1e-12
        witnesses += len(estimates)
    return dict(passed=True, exhaustiveSubsets=witnesses, seededAllocationCases=52)


def probe(plan, case, out, stockfish):
    # Reuse the sealed private reconstruction/evaluator contract with new cases
    # and seeds. Its with-replacement summary is diagnostic background only.
    case_probe(plan, case, out, stockfish)
    raw = json.loads((out/'result.json').read_text())
    from referee import FowBoard
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    worlds = [FowBoard(f) for f in raw['worldFens']]
    vectors = {a: [int(risk(b, a, case['color'] == 'white')) for b in worlds] for a in raw['tables']}
    n = len(worlds); m = min(plan['proposalLimit'], n); k = min(plan['draws'], n)
    scores = raw['scores']; rng = random.Random(case['seed'])
    pool_repeats = plan['poolReplicates'] if m < n else 1
    variances = {name: [] for name in ('stratifiedUniform', 'stratifiedDanger')}
    mean_checks = []; designs = []
    all_checks = []
    for _ in range(pool_repeats):
        indexes = sorted(rng.sample(range(n), m))
        # Scoring for allocation is strictly limited to the proposal subset.
        local_scores = [scores[i] for i in indexes]
        row = dict(proposalIndexes=indexes, allocations={})
        for name, weighted in (('stratifiedUniform', False), ('stratifiedDanger', True)):
            groups, counts = design(local_scores, k, weighted)
            row['allocations'][name] = counts
            draw = sample(groups, counts, rng)
            assert len(draw) == k and len({indexes[i] for i, _ in draw}) == k
            conditional_variances = []
            for action, vector in vectors.items():
                local = [vector[i] for i in indexes]
                target = statistics.mean(local)
                implied = sum(len(g)/m * statistics.mean(local[i] for i in g) for g in groups)
                assert abs(target - implied) < 1e-12
                conditional_variances.append(variance(local, groups, counts))
            variances[name].append(statistics.mean(conditional_variances))
        designs.append(row)
    # Law of total variance. The proposal-mean variance is exact; only the
    # conditional allocation component is averaged over preregistered pools.
    between = statistics.mean(uniform_variance(v, m) for v in vectors.values())
    baseline = statistics.mean(uniform_variance(v, k) for v in vectors.values())
    assert baseline > 0
    totals = {name: statistics.mean(v) + between for name, v in variances.items()}
    result = dict(passed=True, case=case, privateWorlds=n, proposalWorlds=m, distinctRoots=k,
        poolReplicates=pool_repeats, proposalMeanVariance=between, uniformDistinctVariance=baseline,
        totalVariances=totals,
        dangerToUniformRatio=totals['stratifiedDanger']/baseline,
        dangerToStratifiedRatio=totals['stratifiedDanger']/totals['stratifiedUniform'],
        stratifiedToUniformRatio=totals['stratifiedUniform']/baseline,
        allocationChanges=sum(x['allocations']['stratifiedUniform'] != x['allocations']['stratifiedDanger'] for x in designs),
        designs=designs, meanScoreSeconds=raw['meanScoreSeconds'],
        projectedProposalScoreSeconds=m*raw['meanScoreSeconds'],
        diagnosticOnly=True, strengthEvidence=False, sourceGamesDisjointFromV1=True,
        actualTruthUsed=False, productionIntegration=False,
        note='All32 roots distinct; conditional reference weights sum to1. Scalar exposure variance only. '
             'ForN>256, conditional variance is averaged over128 prespecified proposal pools, '
             'not an exact exhaustive result. Source histories are historical development data.')
    save(out/'stratified-result.json', result)
    print(json.dumps({key:result[key] for key in ('case','privateWorlds','dangerToUniformRatio',
        'dangerToStratifiedRatio','allocationChanges')}), flush=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--case', type=int); p.add_argument('--output', type=Path); p.add_argument('--stockfish')
    p.add_argument('--contracts', action='store_true'); a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    if a.contracts:
        result = contracts(plan['contractSeed']); save(a.output/'contracts.json', result); return
    if a.case is not None: probe(plan, plan['cases'][a.case], a.output, a.stockfish); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        folder = job.run('contracts',[job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
            '--contracts', '--output', job.out/'contracts'],20)
        assert json.loads((folder/'contracts.json').read_text())['passed']
        cases = []
        for i, case in enumerate(plan['cases']):
            folder=job.run(case['id'],[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--case',i,'--output',job.out/case['id'],'--stockfish',job.runtime['stockfish']],plan['caseSeconds']+10)
            cases.append(json.loads((folder/'stratified-result.json').read_text()))
        ratio=statistics.mean(x['dangerToUniformRatio'] for x in cases)
        additional=statistics.mean(x['dangerToStratifiedRatio'] for x in cases)
        improved=sum(x['dangerToUniformRatio']<1 for x in cases)
        cost=statistics.median(x['projectedProposalScoreSeconds'] for x in cases)
        gate=ratio<=.9 and additional<=.98 and improved>=8 and cost<=.25
        save(job.out/'gate.json',dict(passed=True,mechanismPassed=gate,cases=len(cases),
            meanRatioToUniform=ratio,meanRatioToStratified=additional,improvedCases=improved,
            medianProjectedScoreSeconds=cost,defaultChange=False,strengthEvidence=False,
            next='Separate grouped validation and solver integration required; no games authorized.' if gate
                 else 'Preserve negative evidence; do not integrate static-value sampling or tune coefficients on these histories.'))


if __name__ == '__main__': main()
