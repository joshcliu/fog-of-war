"""Real-controller parity, private-turn and interruption checks; no games."""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def probe(plan,index,mode,out):
    import chess, fow_bounded as runtime
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_threat_strata import controller as module
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    manifest=json.loads((ROOT/plan['manifest']).read_text());configure(manifest['stockfish'],enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1')
    item=json.loads((ROOT/plan['output']/'private-seal.json').read_text())['cases'][index]
    assert sha(ROOT/item['path'])==item['sha256'];feature=json.loads((ROOT/item['path']).read_text())
    side=feature['side']=='white'
    c=Parent(side,plan['seed']+index) if mode=='parent' else module.Controller(side,plan['seed']+index,threat_strata=mode!='off')
    end=time.monotonic()+plan['preparationSeconds'];original_checkpoint=runtime.checkpoint
    original_sample=module.sample
    def checkpoint(solution):
        original_checkpoint(solution)
        if mode=='cancel' and solution.iterations>=1:runtime.CURRENT.search_deadline=time.monotonic()-.001
    def sampling(*args,**kwargs):
        if mode=='timeout':kwargs['seconds']=0.
        return original_sample(*args,**kwargs)
    try:
        for ply,text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
            if ply%2==int(not side):
                c.enum.advance(min(end,time.monotonic()+plan['endpointSeconds']))
                assert c.enum.native.finished() and not c.enum.native.stats()[4] and c.enum.size>0
            assert time.monotonic()<end
        expected=c.enum.snapshot
        with patch.object(Path,'read_text',portable_read),patch.object(runtime,'checkpoint',checkpoint),patch.object(module,'sample',sampling):
            move,row=c.play([],180.,2.,1 if mode=='one' else plan['iterations'])
        assert runtime.CURRENT is None
        assert 'sample_root_fens' not in vars(c.enum) and 'choose_move' not in vars(c.strategy._engine)
        assert c.enum.snapshot.endpoint==expected.endpoint and c.enum.snapshot.digest==expected.digest
        assert move in c.history.legal_moves() and row['error'] is None
        assert row['decisionSeconds']<=row['budgetSeconds']+.10
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        audit_decision(row,c.history.current,feature['side']);audit_idle(row)
        if mode=='cancel':assert row['searchInterrupted'] and row['iterations']==1
        elif row['source']!='book':assert not row['searchInterrupted'] and row['iterations']==(1 if mode=='one' else plan['iterations'])
        reports=row.get('threatStrata',[])
        if mode not in ('parent','off') and plan['cases'][index]['expectApplied']:
            assert len(reports)==1 and reports[0]['applied']
            report=reports[0]
            assert report['completed']==(mode!='timeout') and report['seconds']<=.055
            assert report['endpoint']==row['endpoint'] and report['digest']==row['digest']
            assert len(set(report['roots']))==32 and set(report['roots'])==set(row['roots'])
        sol=c.strategy._engine.last_solution
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],treeNodes=row['treeNodes'],
            source=row['source'],endpoint=row['endpoint'],digest=row['digest'],
            policy={m.uci():v for m,v in sol.strategy_at_root.items()} if sol else {},
            values={m.uci():v for m,v in sol.action_values_at_root.items()} if sol else {},
            rng=repr(c.strategy._engine.rng.getstate()),risk=row['kingGuard'].get('counts') if row['kingGuard'] else None)
        save(out/'decision.json',row)
        return dict(passed=True,mode=mode,id=feature['id'],fingerprint=fingerprint,sampling=reports,
                    privateReconstructionOutsideTurnBudget=True,strengthEvidence=False,newGames=0)
    finally:c.close()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=['prepare','probe']);p.add_argument('--mode');p.add_argument('--index',type=int)
    p.add_argument('--output',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.stage:
        try:
            if a.stage=='prepare':
                from benchmarks.misty_repetition.controller_checks import prepare
                result=prepare(plan,a.output)
            else:result=probe(plan,a.index,a.mode,a.output)
            save(a.output/'result.json',result)
        except BaseException as exc:save(a.output/'failure.json',dict(passed=False,error=repr(exc)));raise
        return
    assert json.loads((ROOT/plan['priorGate']).read_text())['passed']
    with locked_job(a.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])))
        def run(label,stage,mode=None,index=None):
            output=job.out if stage=='prepare' else job.out/label
            cmd=[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--stage',stage,'--output',output]
            if mode is not None:cmd+=['--mode',mode]
            if index is not None:cmd+=['--index',index]
            job.run(label,cmd,plan['childSeconds']);result=json.loads((output/'result.json').read_text());assert result['passed'];return result
        run('prepare','prepare');results=[]
        for index,case in enumerate(plan['cases']):
            parent=run(case['id']+'-parent','probe','parent',index)
            off=run(case['id']+'-off','probe','off',index)
            assert parent['fingerprint']==off['fingerprint'],'Default-off parity'
            on=run(case['id']+'-on','probe','on',index)
            if not case['expectApplied']:assert off['fingerprint']==on['fingerprint'],'Opening no-change parity'
            results.append(dict(id=case['id'],defaultOffParity=True,sampling=on['sampling']))
        index=len(plan['cases'])-1
        one=run('checkpoint-one','probe','one',index);cancel=run('checkpoint-cancel','probe','cancel',index)
        assert one['fingerprint']==cancel['fingerprint'],'Interrupted completed policy changed'
        timeout=run('sampler-timeout','probe','timeout',index)
        save(job.out/'gate.json',dict(passed=True,cases=results,completedPolicyRetained=True,
             samePoolTimeoutCompletedTurn=timeout['fingerprint']['source']=='search',
             defaultEnabled=False,newGames=0,strengthEvidence=False,linuxValidated=False,
             limitation='Prepared private beliefs and fixed-work controller checks; no full-game clock or strength claim.',
             next='Independent audit and Linux qualification after current remote source owner releases.'))


if __name__=='__main__':main()
