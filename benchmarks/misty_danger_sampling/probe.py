"""Private-world sampling diagnostic. Never installs a policy or prunes beliefs.

Stockfish priority is explicitly separate from the uniform reference measure.
The importance estimator below applies to independent draws WITH replacement;
it is not an importance correction for the production distinct-root sampler.
"""
import argparse
import json
import math
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def proposal(values):
    assert values and all(math.isfinite(v) and -1 <= v <= 1 for v in values)
    # Fixed, bounded 1..5 danger multiplier; half the mass remains uniform.
    h = [1 + 4 * (1 - v) / 2 for v in values]
    n, z = len(values), sum(h)
    q = [.5 / n + .5 * x / z for x in h]
    assert abs(sum(q) - 1) < 1e-12 and min(q) >= .5 / n
    return q


def moment(values, q, draws):
    n = len(values)
    mean = sum(values) / n
    corrected_mean = sum(prob * (v / (n * prob)) for prob, v in zip(q, values))
    assert abs(corrected_mean - mean) < 1e-12
    variance = max(0., sum(v * v / prob for v, prob in zip(values, q)) / n**2 - mean**2) / draws
    naive = sum(prob * v for prob, v in zip(q, values))
    return dict(mean=mean, correctedMean=corrected_mean, variance=variance,
                naiveMean=naive, naiveBias=naive - mean)


def contracts():
    q = proposal([1.] * 90 + [-1.] * 10)
    r = moment([0.] * 90 + [1.] * 10, q, 32)
    assert abs(r['mean'] - .1) < 1e-12 and r['naiveBias'] > .1
    assert proposal([0.] * 7) == [1 / 7] * 7
    try: proposal([float('nan')])
    except AssertionError: pass
    else: raise AssertionError('Nonfinite priority accepted')
    return dict(passed=True, knownMixtureDangerMass=sum(q[90:]),
                correctedDangerMass=r['correctedMean'], naiveBias=r['naiveBias'])


def case_probe(plan, case, out, stockfish):
    import chess
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct, risk
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(stockfish)
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.cfr.leaf_eval import set_king_aware_leaf
    set_king_aware_leaf(False)  # Isolate static SF priority; no added threat signal.
    started = time.monotonic()
    wire, own = private_fixture(ROOT / case['replay'], case['color'])
    rows = {r['ply']: r for r in map(json.loads, (ROOT / case['metrics']).read_text().splitlines())}
    first, last = case['plies']; old, new = rows[first], rows[last]
    side = case['color'] == 'white'
    assert len(set(old['roots'])) == old['currentWorlds']
    assert old['move'] == own[first] and new['move'] == own[last]
    worlds, paths = reconstruct(old['roots'], own[first], [wire[p] for p in range(first, last + 1)],
                                side, started + plan['caseSeconds'])
    fens = sorted(worlds); n = len(fens)
    assert n == case['endpointWorlds'] == new['currentWorlds'] and 33 <= n <= 1000
    assert set(new['roots']) <= set(fens)
    actions = sorted(new['kingGuard']['counts'])
    assert all(observation(worlds[f], side) == wire[last] for f in fens)
    assert all({m.uci() for m in fow_moves(worlds[f])} == set(actions) for f in fens)
    exposures = {m: [int(risk(worlds[f], m, side)) for f in fens] for m in actions}
    assert {m: [n, sum(x)] for m, x in exposures.items()} == new['kingGuard']['counts']
    # No actual referee board, opponent action or result is consulted by scoring.
    scores, score_times, score_sources = [], [], []
    with StockfishLeafEval(path=stockfish, use_lean=True, cache_size=4096) as evaluator:
        for fen in fens:
            assert time.monotonic() - started < plan['caseSeconds']
            board = chess.Board(fen)
            t = time.monotonic()
            if not board.is_valid():
                value, source = 0., 'neutral-orthodox-invalid'
            else:
                fallback_before = evaluator.fallback_count
                value, source = evaluator.evaluate(board, side), 'stockfish-depth1'
                assert evaluator.fallback_count == fallback_before, 'Unexpected evaluator fallback'
            scores.append(value); score_sources.append(source); score_times.append(time.monotonic() - t)
        assert evaluator.restart_count == 0, 'Unexpected Stockfish restart'
    q = proposal(scores); p = [1 / n] * n; k = plan['draws']
    tables = {}
    for move, vector in exposures.items():
        base, weighted = moment(vector, p, k), moment(vector, q, k)
        tables[move] = dict(uniformWithReplacement=base, weightedWithReplacement=weighted,
                           uniformDistinctVariance=base['variance'] * (n - k) / (n - 1))
    # Paired RNG sensitivity check; repeated draws are not independent games.
    # Exact moments above, not Monte Carlo luck, determine the mechanism gate.
    rng = random.Random(case['seed'])
    cumulative = []; total = 0.
    for prob in q: total += prob; cumulative.append(total)
    from bisect import bisect_left
    empirical = {arm: [] for arm in ('uniform', 'weighted', 'distinct')}
    chosen = new['move']; target = exposures[chosen]; exact = sum(target) / n
    for _ in range(plan['replicates']):
        uniforms = [rng.random() for _ in range(k)]
        a = [min(n - 1, int(u * n)) for u in uniforms]
        b = [min(n - 1, bisect_left(cumulative, u)) for u in uniforms]
        c = rng.sample(range(n), k)
        empirical['uniform'].append((sum(target[i] for i in a) / k - exact)**2)
        empirical['weighted'].append((sum(target[i] / (n * q[i]) for i in b) / k - exact)**2)
        empirical['distinct'].append((sum(target[i] for i in c) / k - exact)**2)
    baseline_var = sum(v['uniformWithReplacement']['variance'] for v in tables.values()) / len(tables)
    weighted_var = sum(v['weightedWithReplacement']['variance'] for v in tables.values()) / len(tables)
    distinct_var = sum(v['uniformDistinctVariance'] for v in tables.values()) / len(tables)
    assert baseline_var > 0
    result = dict(passed=True, diagnosticOnly=True, strengthEvidence=False, case=case,
        privateWorldCount=n, paths=len(paths), actions=len(actions), chosen=chosen,
        scores=scores, scoreSources=score_sources, worldFens=fens, proposal=q,
        tables=tables, uniformWithReplacementVariance=baseline_var,
        weightedWithReplacementVariance=weighted_var, uniformDistinctVariance=distinct_var,
        varianceRatioToUniform=weighted_var / baseline_var,
        varianceRatioToDistinct=weighted_var / distinct_var,
        expectedUniqueRoots=sum(1 - (1 - prob)**k for prob in q),
        worstAbsoluteNaiveBias=max(abs(v['weightedWithReplacement']['naiveBias']) for v in tables.values()),
        empiricalChosenMoveMSE={a: sum(v) / len(v) for a, v in empirical.items()},
        totalScoringSeconds=sum(score_times), meanScoreSeconds=sum(score_times)/n,
        projected256ScoringSeconds=256 * sum(score_times)/n,
        totalSeconds=time.monotonic() - started,
        refereeTruthUsed=False, productionCandidateChanged=False,
        note='Static SF proposal on all reconstructed retained worlds, not the full historical infoset. '
             'Neutral priority for orthodox-invalid FoW worlds. With-replacement importance correction '
             'is for scalar risk measurement only, not a CFR/gadget integration. Projected cost excludes '
             'engine startup and reconstruction. Historical targeted cases are not held-out strength evidence.')
    save(out / 'result.json', result)
    print(json.dumps({key: result[key] for key in ('case', 'privateWorldCount', 'varianceRatioToUniform',
        'varianceRatioToDistinct', 'expectedUniqueRoots', 'worstAbsoluteNaiveBias', 'projected256ScoringSeconds')}), flush=True)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--case', type=int); p.add_argument('--output', type=Path); p.add_argument('--stockfish')
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    if a.case is not None:
        contracts(); case_probe(plan, plan['cases'][a.case], a.output, a.stockfish); return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish']) == job.runtime['stockfishSha256']
        cases = []
        for i, case in enumerate(plan['cases']):
            folder = job.run(case['id'], [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                '--case', i, '--output', job.out/case['id'], '--stockfish', job.runtime['stockfish']], plan['caseSeconds'] + 10)
            cases.append(json.loads((folder/'result.json').read_text()))
        ratio = sum(x['varianceRatioToUniform'] for x in cases)/len(cases)
        wins = sum(x['varianceRatioToUniform'] < 1 for x in cases)
        costs = sorted(x['projected256ScoringSeconds'] for x in cases)
        passed = ratio <= .9 and wins >= 8 and costs[len(costs)//2] <= .25
        save(job.out/'gate.json', dict(passed=True, mechanismPassed=passed, cases=len(cases),
            meanVarianceRatio=ratio, improvedCases=wins,
            meanRatioToDistinct=sum(x['varianceRatioToDistinct'] for x in cases)/len(cases),
            medianProjected256ScoringSeconds=costs[len(costs)//2],
            strengthEvidence=False, selectionAuthorized=False,
            next='Separate grouped validation and solver integration required; no games authorized by this gate.'
                 if passed else 'Do not integrate static-value sampling. Record mechanism failure; no coefficient tuning on these cases.'))


if __name__ == '__main__': main()
