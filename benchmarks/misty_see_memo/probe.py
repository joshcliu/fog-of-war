"""Fixed private-input SEE reuse diagnostic; never launches a game."""
import argparse
import json
import os
from pathlib import Path
import random
import statistics
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.probe import export, RecordedPool
from benchmarks.misty_see_memo.observe import memoize_see


def read(p): return json.loads(Path(p).read_text())


def compare(plan,out):
    import chess
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'],enabled=True)
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr import gt_cfr
    PROFILES['v1.6'].apply_process_flags()
    original=gt_cfr._see_gain
    with memoize_see(gt_cfr,runtime): assert gt_cfr._see_gain is original
    # Scope, cache-hit deadline, turn isolation, bounded size and restoration.
    board=chess.Board('7k/8/8/8/3p4/4R3/8/K7 b - - 0 1')
    contracts=[]
    with memoize_see(gt_cfr,runtime,enabled=True,capacity=2) as stats:
        before=board.fen(); expected=original(board,chess.E3)
        for index in range(2):
            with runtime.Turn(float('inf'),float('inf'),index,'fixture',phase='commit') as turn:
                turn.guard_active=True
                actual=gt_cfr._see_gain(board,chess.E3)
                assert actual==expected and board.fen()==before
                hits=stats['hits']; assert gt_cfr._see_gain(board,chess.E3)==expected
                assert stats['hits']==hits+1
                turn.deadline=time.monotonic()-1
                try: gt_cfr._see_gain(board,chess.E3)
                except runtime.BudgetExpired: pass
                else: raise AssertionError('Cached result escaped deadline')
        assert stats['turns']==2 and stats['peakEntries']<=2
        contracts.append(dict(cacheHits=True,deadlineOnHit=True,turnIsolation=True,capacityBound=True))
        try:
            with memoize_see(gt_cfr,runtime,enabled=True): pass
        except RuntimeError: pass
        else: raise AssertionError('Nested observer allowed')
    assert gt_cfr._see_gain is original
    calls=[0]
    def once_failing(board,target):
        calls[0]+=1
        if calls[0]==1: raise runtime.BudgetExpired('fault before value publication')
        return 37
    with patch.object(gt_cfr,'_see_gain',once_failing), memoize_see(gt_cfr,runtime,enabled=True) as stats:
        with runtime.Turn(float('inf'),float('inf'),0,'exception',phase='commit'):
            try: gt_cfr._see_gain(board,chess.E3)
            except runtime.BudgetExpired: pass
            else: raise AssertionError('Fault swallowed')
            assert stats['inserts']==0
            assert gt_cfr._see_gain(board,chess.E3)==37 and calls[0]==2
    assert gt_cfr._see_gain is original
    contracts.append(dict(exceptionNotCached=True,restored=True,defaultOffIdentity=True))
    save(out/'contracts.json',contracts)
    seal=read(out/'export-result.json');assert seal['privateSha256']==sha(out/'inputs.json')
    cases=read(out/'inputs.json')['cases']; results=[]; deadline=[]

    def invoke(case,enabled,seconds=None,interrupt=None):
        pool=RecordedPool(case['roots']);seed=plan['seed']
        engine=SimpleNamespace(enumerator=pool,perspective=case['side']=='white',rng=random.Random(seed),
            _hv_prune_adaptive=None,_hv_prune_tau=None,_hv_prune_pref=None,
            _hv_prune_pmax=None,_hv_prune_king_floor=None)
        move=chess.Move.from_uci(case['move'])
        values={chess.Move.from_uci(m):v for m,v in case['values'].items()}
        checks=[0]; evaluations=[0]; real_check=runtime.guard_check
        def check():
            checks[0]+=1
            if interrupt is not None and checks[0]>=interrupt:
                engine.rng.random()
                raise runtime.BudgetExpired('injected atomic-guard cancellation')
            return real_check()
        def counted(board,target):
            evaluations[0]+=1
            return original(board,target)
        start=time.monotonic(); end=float('inf') if seconds is None else start+seconds+.01
        with patch.object(gt_cfr,'_see_gain',counted), patch.object(runtime,'guard_check',check), \
                memoize_see(gt_cfr,runtime,enabled=enabled,capacity=plan['capacity']) as stats:
            with runtime.Turn(end,end,0,'private-fixed-guards',phase='commit') as turn:
                first=engine_v2.EngineV2._commit_material_check(engine,move,values)
                last=engine_v2.EngineV2._catastrophe_prune(engine,first,values,float(os.environ.get('FOW_HV_PRUNE_FRAC','0')),{move:1.})
            elapsed=time.monotonic()-start
            cache=dict(stats) if stats else None
        assert gt_cfr._see_gain is original and runtime.CURRENT is None
        assert last.uci() in case['legal']
        for g in turn.guards:
            if not g['completed']: assert g['input']==g['output']
        assert len(turn.guards)==2
        if seconds is not None: assert elapsed<=seconds+.05
        if interrupt is not None: assert engine.rng.getstate()==random.Random(seed).getstate()
        return dict(move=last.uci(),stageMoves=[(g['input'],g['output']) for g in turn.guards],
            completed=all(g['completed'] for g in turn.guards),stageCompleted=[g['completed'] for g in turn.guards],
            seconds=elapsed,evaluations=evaluations[0],cache=cache,samples=pool.samples,
            rng=repr(engine.rng.getstate()))

    for case in cases:
        full=[(enabled,invoke(case,enabled)) for enabled in (False,True,True,False)]
        assert all(r['completed'] for _,r in full)
        for field in ('move','stageMoves','samples','rng'):
            assert all(r[field]==full[0][1][field] for _,r in full), (case['id'],field)
        results.append(dict(id=case['id'],roots=len(case['roots']),
            baselineSeconds=statistics.median(r['seconds'] for a,r in full if not a),
            memoSeconds=statistics.median(r['seconds'] for a,r in full if a),
            baselineEvaluations=full[0][1]['evaluations'],memoEvaluations=full[1][1]['evaluations'],
            cache=full[1][1]['cache'],move=full[0][1]['move']))
        for seconds in plan['deadlinesSeconds']:
            for order,arms in enumerate(((False,True),(True,False))):
                pair={}
                for enabled in arms: pair['memo' if enabled else 'baseline']=invoke(case,enabled,seconds)
                deadline.append(dict(id=case['id'],seconds=seconds,order=order,
                    baselineComplete=pair['baseline']['completed'],memoComplete=pair['memo']['completed'],
                    baselineMove=pair['baseline']['move'],memoMove=pair['memo']['move']))
        save(out/'full.json',results);save(out/'deadlines.json',deadline)
    cancellations=[]
    for case in cases[:2]:
        for at in (1,2,5,25):
            for enabled in (False,True):
                r=invoke(case,enabled,interrupt=at)
                assert not r['completed']
                cancellations.append(dict(id=case['id'],enabled=enabled,at=at,passed=True))
    save(out/'cancellations.json',cancellations)
    ratio=sum(r['memoSeconds'] for r in results)/sum(r['baselineSeconds'] for r in results)
    eval_ratio=sum(r['memoEvaluations'] for r in results)/sum(r['baselineEvaluations'] for r in results)
    rescued=sum(not r['baselineComplete'] and r['memoComplete'] for r in deadline)
    regressed=sum(r['baselineComplete'] and not r['memoComplete'] for r in deadline)
    return dict(passed=ratio<=.8 and eval_ratio<=.7 and rescued-regressed>=4,
        integrityPassed=True,cases=len(cases),elapsedRatio=ratio,evaluationRatio=eval_ratio,
        extraCompletions=rescued,fewerCompletions=regressed,deadlinePairs=len(deadline),
        cancellationChecks=len(cancellations),privateSha256=seal['privateSha256'],
        strengthEvidence=False,newGames=0,automaticGameLaunch=False,
        limitations=plan['limitations'])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',choices=('export','compare'));args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output']
    if args.stage:
        result=export(plan,out) if args.stage=='export' else compare(plan,out)
        save(out/('export-result.json' if args.stage=='export' else 'gate.json'),result)
        return
    with locked_job(args.plan) as job:
        for stage in ('export','compare'):
            job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--stage',stage],plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__=='__main__':main()
