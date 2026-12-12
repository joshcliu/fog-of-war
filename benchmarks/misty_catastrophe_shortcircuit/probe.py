"""A policy-equivalence and cost gate, not a playing-strength experiment."""
import argparse
import json
import math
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
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_lazy_material.probe import RecordedPool
from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit


def read(p):return json.loads(Path(p).read_text())


def export(plan,out):
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from referee import FowBoard,observation
    cases=[]
    for stream in plan['streams']:
        replay=read(ROOT/stream['replay'])
        rows=[json.loads(s) for s in (ROOT/stream['metrics']).read_text().splitlines()]
        row=next(r for r in rows if r['ply']==stream['ply'])
        wires={e['ply']:e['text'] for e in replay['protocol']['events'] if e['direction']=='input'
            and e['side']==stream['side'] and len(e['text'])==64 and set(e['text'])<=set('?-PNBRQKpnbrqk')}
        history=PrivateHistory(stream['side']=='white')
        for p in range(row['ply']+1):history.accept(wires[p])
        audit_decision(row,history.current,stream['side'])
        legal={m.uci() for m in history.legal_moves()}; values=row['kingGuard']['values']
        assert set(values)<=legal and all(math.isfinite(v) for v in values.values())
        move=row['guards'][1]['input'];assert move in legal and move in values
        for fen in row['roots']:
            board=FowBoard(fen)
            assert board.turn==history.side and observation(board,history.side)==history.current
        cases.append(dict(id=stream['id'],side=stream['side'],ply=row['ply'],observation=history.current,
            roots=row['roots'],values=values,move=move,legal=sorted(legal)))
    assert len(cases)==17
    save(out/'inputs.json',dict(cases=cases,refereeTruthIncluded=False))
    return dict(passed=True,cases=len(cases),privateSha256=sha(out/'inputs.json'))


def compare(plan,out):
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'],enabled=True)
    import chess
    import fow_bounded as runtime
    from fow_chess import engine_v2
    from fow_chess.engine_profile import PROFILES
    from fow_chess.cfr import gt_cfr
    PROFILES['v1.6'].apply_process_flags()
    original=engine_v2.EngineV2._catastrophe_prune
    candidate=make_shortcircuit(engine_v2)
    assert engine_v2.EngineV2._catastrophe_prune is original
    assert read(out/'export-result.json')['privateSha256']==sha(out/'inputs.json')
    cases=read(out/'inputs.json')['cases'];full=[];deadlines=[];contracts=[]
    real_mmg=gt_cfr._max_opponent_material_gain

    def invoke(case,fn,seconds=None,mixed=False,adaptive=None,interrupt=None):
        pool=RecordedPool(case['roots']);engine=SimpleNamespace(enumerator=pool,perspective=case['side']=='white',
            rng=random.Random(plan['seed']),_hv_prune_adaptive=adaptive,_hv_prune_tau=None,
            _hv_prune_pref=None,_hv_prune_pmax=None,_hv_prune_king_floor=None)
        move=chess.Move.from_uci(case['move']);values={chess.Move.from_uci(m):v for m,v in case['values'].items()}
        strategy={m:(i+1)/sum(range(1,len(values)+1)) for i,m in enumerate(values)} if mixed else {move:1.}
        calls=[0];checks=[0];real_check=runtime.guard_check
        def counted(*args):calls[0]+=1;return real_mmg(*args)
        def check():
            checks[0]+=1
            if interrupt is not None and checks[0]>=interrupt:
                engine.rng.random();raise runtime.BudgetExpired('injected guard interruption')
            real_check()
        before=engine.rng.getstate();start=time.monotonic();end=float('inf') if seconds is None else start+seconds+.01
        with patch.object(gt_cfr,'_max_opponent_material_gain',counted),patch.object(runtime,'guard_check',check):
            with runtime.Turn(end,end,0,'fixed-prune-input',phase='commit') as turn:
                result=fn(engine,move,values,.12 if adaptive is False else float(os.environ.get('FOW_HV_PRUNE_FRAC','0')),strategy)
        elapsed=time.monotonic()-start
        assert len(turn.guards)==1 and runtime.CURRENT is None and not turn.guard_active
        completed=turn.guards[0]['completed']
        if not completed:assert result==move and engine.rng.getstate()==before
        assert result.uci() in case['legal']
        if seconds is not None:assert elapsed<=seconds+.05
        return dict(move=result.uci(),completed=completed,seconds=elapsed,materialCalls=calls[0],
            samples=pool.samples,rng=repr(engine.rng.getstate()))

    for case in cases:
        trials=[]
        for enabled in (False,True,True,False):trials.append((enabled,invoke(case,candidate if enabled else original)))
        assert all(r['completed'] for _,r in trials)
        for field in ('move','rng','samples'):
            assert all(r[field]==trials[0][1][field] for _,r in trials),(case['id'],field)
        full.append(dict(id=case['id'],move=trials[0][1]['move'],roots=len(case['roots']),
            baselineSeconds=statistics.median(r['seconds'] for a,r in trials if not a),
            candidateSeconds=statistics.median(r['seconds'] for a,r in trials if a),
            baselineCalls=trials[0][1]['materialCalls'],candidateCalls=trials[1][1]['materialCalls']))
        # Both policy branches and nonuniform mixed strategies, outside timing gates.
        for adaptive,mixed in ((None,True),(False,False),(False,True)):
            a=invoke(case,original,mixed=mixed,adaptive=adaptive)
            b=invoke(case,candidate,mixed=mixed,adaptive=adaptive)
            assert a['completed'] and b['completed']
            assert all(a[k]==b[k] for k in ('move','rng','samples'))
            contracts.append(dict(id=case['id'],adaptive=adaptive,mixed=mixed,passed=True))
        for seconds in plan['deadlinesSeconds']:
            for order,arms in enumerate(((False,True),(True,False))):
                pair={a:invoke(case,candidate if a else original,seconds) for a in arms}
                deadlines.append(dict(id=case['id'],seconds=seconds,order=order,
                    baselineComplete=pair[False]['completed'],candidateComplete=pair[True]['completed']))
        save(out/'full.json',full);save(out/'deadlines.json',deadlines)
    for case in cases[:2]:
        for at in (1,2,5,25):
            for fn in (original,candidate):
                r=invoke(case,fn,interrupt=at);assert not r['completed']
                contracts.append(dict(id=case['id'],interrupt=at,candidate=fn is candidate,passed=True))
    assert engine_v2.EngineV2._catastrophe_prune is original
    save(out/'contracts.json',contracts)
    ratio=sum(r['candidateSeconds'] for r in full)/sum(r['baselineSeconds'] for r in full)
    calls=sum(r['candidateCalls'] for r in full)/sum(r['baselineCalls'] for r in full)
    rescued=sum(not r['baselineComplete'] and r['candidateComplete'] for r in deadlines)
    regressed=sum(r['baselineComplete'] and not r['candidateComplete'] for r in deadlines)
    return dict(passed=ratio<=.6 and calls<=.5 and rescued-regressed>=4,integrityPassed=True,
        cases=len(full),elapsedRatio=ratio,materialCallRatio=calls,extraCompletions=rescued,
        fewerCompletions=regressed,deadlinePairs=len(deadlines),contracts=len(contracts),
        strengthEvidence=False,newGames=0,automaticGameLaunch=False,limitations=plan['limitations'])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',choices=('export','compare'));args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output']
    if args.stage:
        result=export(plan,out) if args.stage=='export' else compare(plan,out)
        save(out/('export-result.json' if args.stage=='export' else 'gate.json'),result);return
    with locked_job(args.plan) as job:
        for stage in ('export','compare'):
            job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--stage',stage],plan['processSeconds'])
        job.record(mechanismGatePassed=read(out/'gate.json')['passed'])


if __name__=='__main__':main()
