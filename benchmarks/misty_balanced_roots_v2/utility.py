"""Fresh-history test of actual deadline-aware samples, including every abort."""
import argparse
import json
from pathlib import Path
import random
import statistics
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def audit_contracts(plan):
    import copy
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_balanced_roots_v2.wire import audit_sampling
    history=PrivateHistory(False)
    fixture=json.loads((ROOT/plan['normalCase']).read_text())
    for event in fixture['events'][:4]:history.accept(event['observation'])
    source=ROOT/plan['correctionOutput']
    for mode in ['on','partial','deadline','late']:
        row=json.loads((source/mode/'decision.json').read_text())
        audit_sampling(row,history,False)
    row=json.loads((source/'on/decision.json').read_text());rejected=0
    changes=[('version',1),('branchChosenBeforeRootDraw',False),('fallbackSource','original uniform'),
        ('endpoint',-1),('generation',-1),('poolWorlds',65),('equalRootWeights',False),
        ('stratumSamples',[8,8,8,7]),('poolSha256','bad')]
    for key,value in changes:
        bad=copy.deepcopy(row);bad['balancedRoots'][0][key]=value
        try:audit_sampling(bad,history,False)
        except AssertionError:rejected+=1
        else:raise AssertionError('Accepted corrupted sampling metadata: '+key)
    bad=copy.deepcopy(row);bad['roots'][1]=bad['roots'][0]
    try:audit_sampling(bad,history,False)
    except AssertionError:rejected+=1
    else:raise AssertionError('Accepted duplicate roots')
    return dict(passed=True,realRows=4,corruptionsRejected=rejected,strengthEvidence=False)


def probe(plan, case, stockfish, out):
    from benchmarks.misty_deadline_contract.adapter import configure, LedgerEnumerator
    configure(stockfish)
    import chess
    import fow_bounded as runtime
    from referee import observation, fow_moves
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.cfr.leaf_eval import set_king_aware_leaf
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct, risk
    from benchmarks.misty_balanced_roots_v2 import runtime as module
    from benchmarks.misty_balanced_roots_v2.sampling import pool_size, draw
    from benchmarks.misty_danger_sampling.action_disagreement import estimate
    set_king_aware_leaf(False)
    start = time.monotonic(); end = start+plan['caseSeconds']
    wire, own = private_fixture(ROOT/case['replay'], case['color'])
    rows = {r['ply']:r for r in map(json.loads, (ROOT/case['metrics']).read_text().splitlines()) if 'ply' in r}
    first, last = case['plies']; old, new = rows[first], rows[last]; side = case['color']=='white'
    assert old['enumerationComplete'] and new['enumerationComplete'] and last == first+2
    assert len(set(old['roots'])) == len(old['roots']) == old['currentWorlds'] > 0
    assert own[first] == old['move'] and own[last] == new['move']
    worlds, _ = reconstruct(old['roots'], own[first], [wire[p] for p in range(first,last+1)], side, end)
    fens = sorted(worlds); n = len(fens); actions = sorted(new['kingGuard']['counts'])
    assert 64 <= n == case['endpointWorlds'] == new['currentWorlds'] <= 1000 and len(actions)>=2
    assert all(observation(b,side) == wire[last] for b in worlds.values())
    assert all(sorted(m.uci() for m in fow_moves(b)) == actions for b in worlds.values())
    assert {a:[n,sum(risk(b,a,side) for b in worlds.values())] for a in actions} == new['kingGuard']['counts']
    # Measure unmodified V2 before constructing the offline action-value oracle.
    # A fresh evaluator per repetition prevents full-table/cache leakage.
    attempts = []
    for rep in range(plan['timingReplicates']):
        assert time.monotonic() < end
        seed = case['seed']+rep
        enum = LedgerEnumerator(side,seed,initial_fens=fens); enum.advance(time.monotonic()+1.)
        assert enum.size == n and enum.native.finished()
        snapshot = enum.snapshot
        with StockfishLeafEval(path=stockfish,use_lean=True,cache_size=4096) as evaluator:
            class Engine:
                enumerator = enum
                perspective = side
                _stockfish = evaluator
                rng = random.Random(seed)
                def choose_move(self): return self.enumerator.sample_root_fens(n=32,rng=self.rng)
            engine = Engine(); strategy = SimpleNamespace(_engine=engine); reports = []
            uniform, pool, prepared = [], [], []
            sample, prepare = enum.sample_root_fens, module.prepare
            def observe_sample(*,n,rng,**kwargs):
                result = sample(n=n,rng=rng,**kwargs)
                if n==32: uniform.extend(result)
                else: pool.extend(result)
                return result
            def observe_prepare(*args):
                result = prepare(*args); prepared.append(result[0]); return result
            with patch.object(enum,'sample_root_fens',observe_sample), patch.object(module,'prepare',observe_prepare):
                with runtime.Turn(time.monotonic()+5.,time.monotonic()+4.,0,enum.digest) as turn:
                    turn.enumerator,turn.legal_moves = enum,tuple(chess.Move.from_uci(a) for a in actions)
                    with module.balanced_roots(runtime,strategy,seed,enabled=True,report=reports):
                        selected = engine.choose_move()
            expected_rng=random.Random(seed)
            assert enum.sample_root_fens(n=32,rng=expected_rng)==uniform
            assert engine.rng.getstate()==expected_rng.getstate() and enum.snapshot==snapshot
            assert len(reports)==1 and 0 <= reports[0]['seconds'] <= .30
            event=reports[0]
            assert event['version']==2 and event['branchChosenBeforeRootDraw']
            assert event['fallbackSource']=='same proposal pool' and len(pool)==pool_size(n)
            groups=prepared[0] if event['applied'] else None
            assert selected == draw(pool,groups,module.stream(seed,snapshot,'roots'))
            assert len(set(selected))==32 and set(selected)<=set(fens)
            assert evaluator.fallback_count==evaluator.restart_count==0
            assert 'choose_move' not in vars(engine) and 'sample_root_fens' not in vars(enum)
            attempts.append(dict(seed=seed,event=event,uniformRoots=uniform,candidateRoots=selected))
    save(out/'timed-samples.json',attempts)
    def check(reserve=0.): assert time.monotonic()<end,'Registered case deadline'
    table=[]
    with StockfishLeafEval(path=stockfish,use_lean=True,cache_size=4096) as evaluator:
        for action in actions:
            table.append([module.terminal_score(worlds[f],action,side,evaluator,check) for f in fens])
        assert evaluator.fallback_count==evaluator.restart_count==0
    save(out/'action-table.json',dict(worldFens=fens,actions=actions,values=table,
        refereeTruthUsed=False,source='private retained support; terminal-aware depth1 scalar measurement only'))
    lookup={f:i for i,f in enumerate(fens)}
    exact=[statistics.mean(row) for row in table]; optimum=max(exact)
    regrets={arm:[] for arm in ['uniform','candidate']}
    for attempt in attempts:
        for arm in regrets:
            sample=[(lookup[f],1/32) for f in attempt[arm+'Roots']]
            chosen=estimate(table,sample)
            regrets[arm].append(optimum-exact[chosen])
    result=dict(passed=True,case=case,privateWorlds=n,actions=len(actions),attempts=len(attempts),
        applied=sum(a['event']['applied'] for a in attempts),
        meanDecisionRegret={a:statistics.mean(v) for a,v in regrets.items()},regrets=regrets,
        seconds=time.monotonic()-start,timedSamplesSha256=sha(out/'timed-samples.json'),
        actionTableSha256=sha(out/'action-table.json'),strengthEvidence=False,refereeTruthUsed=False,
        limitations='Every timed sample, including same-pool uniform aborts, is scored. Scalar oracle on retained support is not CFR or actual game value. Mac timing is not Linux timing; evaluator startup excluded from sampler time.')
    save(out/'result.json',result)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--case',type=int);p.add_argument('--wire',type=int)
    p.add_argument('--audit-contracts',action='store_true')
    p.add_argument('--stockfish');p.add_argument('--output',type=Path);a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    if a.audit_contracts:save(a.output/'result.json',audit_contracts(plan));return
    if a.case is not None:probe(plan,plan['cases'][a.case],a.stockfish,a.output);return
    if a.wire is not None:
        from benchmarks.misty_balanced_roots_v2.wire import wire
        save(a.output/'result.json',wire(plan,plan['wireCases'][a.wire],a.stockfish,a.output));return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish'])==job.runtime['stockfishSha256']
        correction=json.loads((ROOT/plan['correctionGate']).read_text())
        assert correction['passed'] and correction['correctionValidated'] and correction['samePoolAbortValidated']
        base=[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve()]
        job.run('wire-audit-contracts',[*base,'--audit-contracts','--output',job.out/'wire-audit-contracts'],30)
        results=[];timing=[]
        for i,case in enumerate(plan['cases']):
            folder=job.run(case['id'],[*base,'--case',i,'--stockfish',job.runtime['stockfish'],'--output',job.out/case['id']],plan['caseSeconds']+10)
            results.append(json.loads((folder/'result.json').read_text()))
            timing.extend(json.loads((folder/'timed-samples.json').read_text()))
        means={a:statistics.mean(r['meanDecisionRegret'][a] for r in results) for a in ['uniform','candidate']}
        improved=sum(r['meanDecisionRegret']['candidate']<r['meanDecisionRegret']['uniform'] for r in results)
        worst=max(r['meanDecisionRegret']['candidate']-r['meanDecisionRegret']['uniform'] for r in results)
        applied=sum(r['applied'] for r in results);times=[t['event']['seconds'] for t in timing]
        passed=means['uniform']>0 and means['candidate']<=.9*means['uniform'] and improved>=5 and worst<=.02 and applied>=192 and statistics.median(times)<=.25
        gate=dict(passed=True,mechanismPassed=passed,processes=1+len(results),cases=len(results),
            meanDecisionRegret=means,improvedCases=improved,worstRegretIncrease=worst,applied=applied,
            attempts=len(timing),medianSamplerSeconds=statistics.median(times),maxSamplerSeconds=max(times),
            strengthEvidence=False,linuxPreflightPassed=False,defaultChanged=False)
        save(job.out/'mechanism-gate.json',gate)
        if not passed:
            save(job.out/'gate.json',dict(gate,wireGames=0,next='Failed fresh utility/cost gate; preserve all cases and do not launch wire/strength games or tune on these histories.'));return
        games=[]
        for i,spec in enumerate(plan['wireCases']):
            folder=job.run(spec['id'],[*base,'--wire',i,'--stockfish',job.runtime['stockfish'],'--output',job.out/spec['id']],spec['timeoutSeconds'])
            games.append(json.loads((folder/'result.json').read_text()))
        assert all(g['passed'] for g in games) and sum(g['applied'] for g in games)>=2
        save(job.out/'gate.json',dict(gate,processes=1+len(results)+len(games),wireGames=len(games),
            wirePlies=sum(g['plies'] for g in games),wireApplied=sum(g['applied'] for g in games),
            next='Separate Linux V2 preflight required after existing cohort completes; no automatic game dispatch.'))


if __name__=='__main__':main()
