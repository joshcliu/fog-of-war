"""Private-history development diagnostic; never runs a strength game."""
import argparse
from collections import Counter
from fractions import Fraction
import itertools
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_threat_strata.sampling import partition, draw, sample


def contracts():
    # Exact enumeration of unequal signatures, equal-size strata and same-pool
    # uniform fallback. Completion may arbitrarily depend on proposal contents.
    inclusion = Counter()
    for pool in itertools.combinations(range(6), 4):
        groups = partition(list(pool), [[int(i >= 3)] for i in pool], ['a'], roots=2)
        choices = list(itertools.product(*groups)) if sum(pool) % 2 else list(itertools.combinations(range(4), 2))
        for chosen in choices:
            for i in chosen:
                inclusion[pool[i]] += Fraction(1, 15*len(choices))
    assert all(inclusion[i] == Fraction(1, 3) for i in range(6))
    fens = list(range(96)); actions = ['a', 'b']
    def full(fen, left): return [(1, int(fen % 3 == 0)), (1, int(fen % 5 == 0))]
    selected, report = sample(fens, actions, True, random.Random(1), random.Random(2), scan=full)
    assert report['completed'] and len(set(selected)) == 32
    calls = [0]
    def partial(fen, left):
        calls[0] += 1
        return full(fen, left) if calls[0] < 4 else None
    got, aborted = sample(fens, actions, True, random.Random(1), random.Random(2), scan=partial)
    assert not aborted['completed'] and aborted['scoredWorlds'] == 3
    assert got == random.Random(2).sample(report['proposal'], 32)
    zero, expired = sample(fens, actions, True, random.Random(1), random.Random(2), seconds=0, scan=full)
    assert zero == got and not expired['completed'] and expired['scoredWorlds'] == 0
    small, _ = sample(list(range(8)), actions, True, random.Random(1), random.Random(2), scan=full)
    assert sorted(small) == list(range(8))
    return dict(passed=True,exactMarginalInclusion='1/3 for every population member',
                conditionalTimeoutUnbiased=True,partialScoresDiscarded=True,distinctRoots=True)


def prepare(plan, out):
    from benchmarks.misty_repetition.controller_checks import prepare as private_prepare
    return private_prepare(plan, out)


def probe(plan, index, out):
    import chess, fow_rust
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_fog_rules.repair import install_rules
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    install_rules()
    sealed = json.loads((ROOT/plan['output']/'private-seal.json').read_text())['cases'][index]
    assert sha(ROOT/sealed['path']) == sealed['sha256']
    feature = json.loads((ROOT/sealed['path']).read_text())
    side = feature['side'] == 'white'; spec = plan['cases'][index]
    history = PrivateHistory(side); enum = LedgerEnumerator(side, plan['seed']+index)
    start = time.monotonic(); end = start+plan['preparationSeconds']
    preparation_failure = None
    for ply, text in enumerate(feature['observations']):
        obs = history.accept(text)
        if ply:
            mover = bool(ply % 2)
            move = chess.Move.from_uci(feature['ownMoves'][str(ply-1)]) if mover == side else None
            enum.append(move, obs)
        if ply % 2 == int(not side):
            enum.advance(min(end, time.monotonic()+plan['endpointSeconds']))
            if not enum.native.finished() or enum.native.stats()[4] or not enum.size:
                preparation_failure = dict(ply=ply,finished=enum.native.finished(),
                                           truncated=enum.native.stats()[4],worlds=enum.size)
                break
        if time.monotonic() >= end:
            preparation_failure = dict(ply=ply,reason='preparation deadline')
            break
    if preparation_failure:
        return dict(passed=True,eligible=False,preparationFailure=preparation_failure,
                    id=spec['id'],strengthEvidence=False)
    assert enum.size == spec['expectedWorlds'], 'Private reconstruction cardinality mismatch'
    fens = sorted(enum.native.get_by_index(list(range(enum.size))))
    actions = sorted(m.uci() for m in history.legal_moves()); n = len(fens)
    moves = [chess.Move.from_uci(a) for a in actions]
    native_moves = [(m.from_square,m.to_square,m.promotion or 0) for m in moves]
    oracle = []
    audit_indices = set(random.Random(plan['seed']+100000+index).sample(range(n), min(n,16)))
    for i, fen in enumerate(fens):
        counts = fow_rust.king_risk_counts([fen],native_moves,side,.05)
        assert counts is not None and all(s == 1 and r in (0,1) for s,r in counts)
        row = [r for s,r in counts]; oracle.append(row)
        if i in audit_indices:
            board = FowBoard(fen)
            assert observation(board,side) == feature['observations'][-1]
            assert sorted(m.uci() for m in fow_moves(board)) == actions
            assert row == [int(risk(board,a,side)) for a in actions]
    save(out/'oracle.json',dict(privateWorlds=fens,actions=actions,risk=oracle,
                               refereeTruthInputs=False,refereeDifferentialWorlds=len(audit_indices)))
    means = [sum(row[j] for row in oracle)/n for j in range(len(actions))]
    variable = [j for j,p in enumerate(means) if 0 < p < 1]
    assert variable
    attempts = []
    for rep in range(plan['replicates']):
        seed = plan['seed']+1000*index+rep
        selected, report = sample(fens,actions,side,random.Random(seed),random.Random(seed+10000000),
                                  seconds=plan['samplerSeconds'])
        uniform = random.Random(seed+10000000).sample(report['proposal'],32)
        def quality(indices):
            estimates = [sum(oracle[i][j] for i in indices)/32 for j in variable]
            return dict(mse=sum((e-means[j])**2 for e,j in zip(estimates,variable))/len(variable),
                        missedThreats=sum(e==0 for e in estimates))
        attempts.append(dict(seed=seed,candidate=quality(selected),uniform=quality(uniform),
                             selected=selected,uniformIndices=uniform,**report))
    save(out/'samples.json',attempts)
    errors = {arm:sum(a[arm]['mse'] for a in attempts)/len(attempts) for arm in ('candidate','uniform')}
    assert errors['uniform'] > 0
    return dict(passed=True,eligible=True,id=spec['id'],worlds=n,actions=len(actions),
                variableActions=len(variable),mse=errors,ratio=errors['candidate']/errors['uniform'],
                completed=sum(a['completed'] for a in attempts),attempts=len(attempts),
                maxSeconds=max(a['seconds'] for a in attempts),
                elapsedChecks=all(a['seconds']<=plan['samplerSeconds']+.005 for a in attempts),
                missedThreats={arm:sum(a[arm]['missedThreats'] for a in attempts) for arm in errors},
                seconds=time.monotonic()-start,oracleSha256=sha(out/'oracle.json'),
                samplesSha256=sha(out/'samples.json'),strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['prepare','contracts','probe']);p.add_argument('--index',type=int)
    p.add_argument('--output',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.stage:
        try:
            result = prepare(plan,a.output) if a.stage=='prepare' else contracts() if a.stage=='contracts' else probe(plan,a.index,a.output)
            save(a.output/'result.json',result)
        except BaseException as exc:
            save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
        def run(label,stage,index=None):
            output=job.out if stage=='prepare' else job.out/label
            cmd=[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--stage',stage,'--output',output]
            if index is not None:cmd+=['--index',index]
            job.run(label,cmd,plan['childSeconds'])
            result=json.loads((output/'result.json').read_text());assert result['passed'];return result
        run('prepare','prepare');run('contracts','contracts')
        cases=[run(c['id'],'probe',i) for i,c in enumerate(plan['cases'])]
        eligible=[c for c in cases if c.get('eligible')]
        attempts=sum(c['attempts'] for c in eligible)
        mean_ratio=sum(c['ratio'] for c in eligible)/len(eligible) if eligible else None
        checks=dict(enoughCases=len(eligible)>=8,
                    meanMseReduction=mean_ratio is not None and mean_ratio<=.90,
                    improvedCases=sum(c['ratio']<1 for c in eligible)>=5,
                    completion=bool(attempts) and sum(c['completed'] for c in eligible)/attempts>=.90,
                    elapsed=bool(eligible) and all(c['elapsedChecks'] for c in eligible))
        save(job.out/'gate.json',dict(passed=all(checks.values()),checks=checks,cases=cases,
              meanMseRatio=mean_ratio,defaultEnabled=False,strengthEvidence=False,newGames=0,
              limitations='Selected development contexts; correlated streams; risk-frequency surrogate on exact retained support. No policy, game-strength, Linux timing or posterior calibration claim.',
              next='Independent audit and separately preregistered controller/Linux qualification only if every gate passes.'))


if __name__=='__main__':main()
