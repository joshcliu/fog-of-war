"""Prospective availability audit for margin-gated stable mixed extraction."""
import argparse
from datetime import datetime,timezone
import json
import os
import shutil
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged,save,sha,hardware_gate
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_capture_expansion.study import select


def read(path):return json.loads(Path(path).read_text())


def decision(plan,arm,feature,out):
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    manifest=read(ROOT/plan['manifest']);done=[]
    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
        assert os.environ.get('FOW_CAPTURE_EXPANSION')!='1'
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_mixed_extraction.observer import observe
        from referee import FowBoard,observation,fow_moves
        side=feature['color']=='white';c=Controller(side,feature['seed'])
        try:
            for ply,text in enumerate(feature['observations']):
                if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
            assert c.enum.digest==feature['originSnapshot']['digest']
            legal=sorted(m.uci() for m in c.history.legal_moves())
            for fen in feature['roots']:
                b=FowBoard(fen)
                assert b.turn==side and observation(b,side)==c.history.current
                assert sorted(m.uci() for m in fow_moves(b))==legal
            c.enum=IdleBudgetEnumerator(side,feature['seed'],initial_fens=feature['roots'])
            engine=c.strategy._engine;engine.enumerator=c.enum;c.enum.advance(time.monotonic()+1.)
            assert c.enum.native.finished() and c.enum.size==len(set(feature['roots']))
            before=dict(snapshot=dict(c.enum.snapshot.__dict__),rng=repr(engine.rng.getstate()))
            with observe(arm=='observer') as observations:
                move,row=c.play([],180.,2.,fixed_iterations=plan['iterations'])
            save(out/'decision.json',row);audit_decision(row,c.history.current,feature['color']);audit_idle(row)
            assert row['source']=='search' and row['error'] is None and not row['searchInterrupted']
            assert row['iterations']==plan['iterations'] and not row['guardIncomplete']
            assert row['kingGuard']['completed'] and row['decisionSeconds']<=row['budgetSeconds']+.1
            assert row['budgetSeconds']==runtime.budget(180.,2.) and row['snapshot']==before['snapshot']
            assert c.enum.rescue_end is None and row['treeNodes']<=8192 and len(row['roots'])<=32
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==row['uci']['hardKills']==0
            assert move.uci() in legal and row['catastropheShortcircuit']['enabled']
            sol=engine.last_solution;policy={m.uci():p for m,p in sol.strategy_at_root.items()}
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy=policy,rng=repr(engine.rng.getstate()),values=row['kingGuard']['values'],risk=row['kingGuard']['counts'])
            if arm=='observer':
                assert len(observations)==1 and observations[0]['rootPolicy']==policy
                assert observations[0]['iterations']==len(observations[0]['strategyHistory'])==plan['iterations']
                assert set(observations[0]['proposal']['distribution'])<=set(legal)
            else:assert not observations
            done.append(dict(passed=True,case=feature['id'],arm=arm,before=before,fingerprint=fingerprint,
                observations=observations,decisionSeconds=row['decisionSeconds'],privateInputsOnly=True,
                rerootedSavedSupport=True,originalTimedTrajectoryReproduced=False,newGames=0,strengthEvidence=False))
        finally:c.close()
    idle_adapter.main=play
    runtime=out/'runtime.json';save(runtime,dict(arms=dict(combined=dict(build=plan['build'],combined=True))))
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    sys.argv=[adapter.__file__,'--correctness-plan',str(runtime),'--correctness-arm','combined',
        *plan['baseFlags'],'--seed',str(feature['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1;save(out/'result.json',done[0])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','select','decision'));p.add_argument('--arm',choices=('parent','observer'))
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.mode:
        if a.mode=='contracts':
            from benchmarks.misty_mixed_extraction.proposal import contracts
            save(a.output/'result.json',contracts())
        elif a.mode=='select':select(plan,a.output)
        else:decision(plan,a.arm,read(ROOT/plan['output']/'selection/cases.json')['cases'][a.index],a.output)
        return
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        attempts=[];deadline=time.monotonic()+plan['wallSeconds']
        def record(**kw):save(out/'progress.json',dict(attempts=attempts,checkedAt=datetime.now(timezone.utc).isoformat(),**kw))
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in read(ROOT/plan['runtimeManifest'])['hashes'].items():assert sha(ROOT/name)==digest,name
        admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
        python=Path(read(ROOT/plan['manifest'])['python'])
        def run(label,mode,*extra):
            verify();current=admission.sample();limits=plan['hostAdmission']
            if (current['load1']>os.cpu_count()*limits['maximumLoadPerLogicalCPU']
                or current['cpuPressure']>limits['maximumCpuPressureAvg10']
                or current['memoryPressure']>limits['maximumMemoryFullAvg10']):
                record(status='waiting for host readiness',pending=label);admission.wait(label)
            save(out/'host-samples'/(label+'.json'),current)
            remaining=deadline-time.monotonic();assert remaining>0,'Wall budget exhausted'
            record(status='running',active=label)
            result=run_logged([python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                __file__,'--plan',a.plan.resolve(),'--mode',mode,'--output',out/label,*extra],
                out/label,0,timeout=min(plan['processSeconds'],remaining),slot_fd=fd)
            attempts.append(dict(label=label,**result));verify();record(status='between processes')
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3,label
            return read(out/label/'result.json')
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed'];save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    target=out/'source-snapshot'/name;target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(ROOT/name,target)
            record(status='waiting for host readiness',pending='startup');admission.wait('startup')
            run('contracts','contracts');run('selection','select')
            cases=read(out/'selection/cases.json')['cases'];groups=[]
            for i,case in enumerate(cases):
                arms=['parent','observer'] if i%2==0 else ['observer','parent']
                results={arm:run(f'case-{i}-{arm}','decision','--arm',arm,'--index',str(i)) for arm in arms}
                assert results['parent']['before']==results['observer']['before']
                assert results['parent']['fingerprint']==results['observer']['fingerprint'],'Observer changed policy/RNG/guards'
                groups.append(dict(case=case['id'],results=results));save(out/'comparisons.json',groups)
            props=[g['results']['observer']['observations'][0]['proposal'] for g in groups]
            nontrivial=sum(p['eligibleRegime'] and p['alternativeMass']>=.05 for p in props)
            gate=dict(passed=len(cases)>=12 and nontrivial>=4,integrityPassed=True,cases=len(cases),
                allExitCases=sum(p['allExit'] for p in props),nonnegativeCurrentMargins=sum(p['currentMarginsNonnegative'] for p in props),
                eligibleRegimeCases=sum(p['eligibleRegime'] for p in props),nontrivialMixCases=nontrivial,
                observerParityCases=len(cases),newGames=0,strengthEvidence=False,automaticGameLaunch=False,
                privateInputsSha256=sha(out/'selection/cases.json'))
            save(out/'gate.json',gate);record(status='completed',gatePassed=gate['passed'])
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc),attempts=attempts));record(status='failed; review required',error=repr(exc));raise


if __name__=='__main__':main()
