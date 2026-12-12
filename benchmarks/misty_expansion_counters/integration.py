"""Private-history applicability of expansion statistics, not a strength test."""
import argparse
import json
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def contracts():
    from benchmarks.misty_expansion_counters import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    calls=[]
    with patch.object(sys,'argv',[adapter.__file__,'--seed','123']),patch.object(parent,'main',lambda:calls.append(sys.argv.copy())):
        adapter.main()
    assert calls==[[parent.__file__,'--seed','123']]
    with patch.object(sys,'argv',[adapter.__file__,'--expansion-statistics']):
        try:adapter.main()
        except ValueError:pass
        else:raise AssertionError('Missing parent configuration accepted')
    return dict(passed=True,defaultOffDelegatesUnchanged=True,incompleteParentRejected=True)


def decision(plan,arm,spec,out):
    build=ROOT/plan['build']/('parent' if arm=='parent' else 'candidate')
    manifest=read(ROOT/plan['manifest'])
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done=[]
    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
        assert (os.environ.get('FOW_EQ_EXPANSION_STATS')=='1') == (arm=='on')
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_hidden_captor.integration import portable_read
        from referee import FowBoard,observation,fow_moves
        feature=read(ROOT/spec['feature'])
        side=feature['color']=='white'
        proof=read(ROOT/spec['privateProof'])
        record=next(c for c in proof['cases'] if c['id']==feature['id'])
        assert proof['passed'] and proof['privateInputsOnly']
        assert record['sha256']==sha(ROOT/spec['feature']) and feature['rerootedCurrentSample']
        c=Controller(side,spec['seed']); engine=c.strategy._engine
        captures=[]; selections=[]
        try:
            for ply,text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
            assert c.enum.digest==feature['originSnapshot']['digest']
            legal=sorted(m.uci() for m in c.history.legal_moves())
            for fen in feature['roots']:
                board=FowBoard(fen)
                assert board.turn==side and observation(board,side)==c.history.current
                assert sorted(m.uci() for m in fow_moves(board))==legal
            c.enum=IdleBudgetEnumerator(side,spec['seed'],initial_fens=feature['roots'])
            engine.enumerator=c.enum;c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size==len(feature['roots'])
            before=dict(snapshot=dict(c.enum.snapshot.__dict__),rng=repr(engine.rng.getstate()))
            wrap=runtime.wrap_eq; get=runtime.EqProxy.__getattr__
            def capture(e):
                result=wrap(e);captures.append(result.engine if isinstance(result,runtime.EqProxy) else result)
                return result
            def traced_get(proxy,name):
                fn=get(proxy,name)
                if name!='select_leaf':return fn
                def traced(*args,**kwargs):
                    value=fn(*args,**kwargs);selections.append([*args,value]);return value
                return traced
            with patch.object(runtime,'wrap_eq',capture),patch.object(runtime.EqProxy,'__getattr__',traced_get),patch.object(Path,'read_text',portable_read):
                move,row=c.play([],spec['clock'],2.,fixed_iterations=spec['iterations'])
            save(out/'decision.json',row)
            audit_decision(row,c.history.current,feature['color']);audit_idle(row)
            assert move in c.history.legal_moves() and row['source'] in ('search','search_checkpoint')
            assert row['snapshot']==before['snapshot'] and c.enum.rescue_end is None
            assert row['budgetSeconds']==runtime.budget(spec['clock'],2.)
            assert row['decisionSeconds']<=row['budgetSeconds']+.1
            assert row['kingGuard']['completed'] and not row['error']
            assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
            assert row['uci']['hardKills']==0 and row['treeNodes']<=8192 and len(row['roots'])<=32
            assert row['catastropheShortcircuit']['enabled']
            if spec['iterations'] is not None:
                assert row['iterations']==spec['iterations'] and not row['searchInterrupted']
            policy={m.uci():p for m,p in engine.last_solution.strategy_at_root.items()}
            assert policy and all(math.isfinite(p) and p>=0 for p in policy.values())
            assert abs(sum(policy.values())-1.)<1e-6
            summaries=[e.expansion_statistics_summary() for e in captures] if arm!='parent' else []
            if arm=='off':assert all(s== (0,0,0,0,False) for s in summaries)
            if arm=='on':assert summaries and sum(s[1] for s in summaries)>0
            assert all(s[1]==s[2] and s[3]>=s[1] for s in summaries)
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest')}
            fingerprint.update(policy=policy,rng=repr(engine.rng.getstate()),selections=selections,
                risk=row['kingGuard']['counts'],values=row['kingGuard']['values'])
            done.append(dict(passed=True,arm=arm,case=spec['id'],seed=spec['seed'],before=before,
                fingerprint=fingerprint,expansionStatistics=summaries,decision=row,
                rerootedPrivateDiagnostic=True,newGames=0,strengthEvidence=False))
        finally:c.close()
    idle_adapter.main=play
    runtime=out/'runtime.json'
    save(runtime,dict(arms=dict(combined=dict(build=str(build.relative_to(ROOT)),combined=True))))
    from benchmarks.misty_expansion_counters import adapter
    sys.argv=[adapter.__file__,*(['--expansion-statistics'] if arm=='on' else []),
        '--correctness-plan',str(runtime),'--correctness-arm','combined',*plan['baseFlags'],
        '--seed',str(spec['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1
    return done[0]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','decision'));p.add_argument('--arm',choices=('parent','off','on'))
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.mode:
        result=contracts() if a.mode=='contracts' else decision(plan,a.arm,plan['cases'][a.index],a.output)
        save(a.output/'result.json',result);return
    with locked_job(a.plan) as job:
        assert read(ROOT/plan['prerequisite'])['passed']
        def run(label,mode,*extra):
            folder=job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--mode',mode,'--output',job.out/label,*extra],plan['processSeconds'])
            return read(folder/'result.json')
        run('contracts','contracts');groups=[]
        for i,spec in enumerate(plan['cases']):
            arms=('parent','off','on') if spec['kind']=='parity' else (('parent','on') if i%2==0 else ('on','parent'))
            rows={arm:run(f'case-{i}-{arm}','decision','--arm',arm,'--index',i) for arm in arms}
            assert all(r['before']==rows['parent']['before'] for r in rows.values())
            assert all(r['fingerprint']['roots']==rows['parent']['fingerprint']['roots'] for r in rows.values())
            if 'off' in rows:assert rows['off']['fingerprint']==rows['parent']['fingerprint']
            changed=rows['parent']['fingerprint']['selections']!=rows['on']['fingerprint']['selections']
            groups.append(dict(case=spec['id'],kind=spec['kind'],changedSelectionPath=changed,arms=rows))
        fixed=[g for g in groups if g['kind']=='fixed']
        changed=sum(g['changedSelectionPath'] for g in fixed)
        save(job.out/'gate.json',dict(passed=changed>=1,engineeringPassed=True,defaultOffParity=True,
            fixedPrivateContexts=len(fixed),changedFixedSelectionPaths=changed,cases=groups,
            protocolSha256=sha(a.plan),newGames=0,strengthEvidence=False,linuxValidated=False,
            limitations='Previously used development contexts re-rooted from authentic private belief samples; not full-history belief recovery or held-out strength.',
            next='Review applicability and timing costs before a separately registered safety/strength study. No automatic games.'))


if __name__=='__main__':main()
