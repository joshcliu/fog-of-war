"""Preregistered root-game oracles and fixed-work private-controller diagnostic."""
import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged,save,sha


def read(path):return json.loads(Path(path).read_text())


def contracts(plan,out):
    build=ROOT/plan['build'];sys.path[:0]=[str(build/'native'),str(build/'source/src')]
    from fow_chess.cfr.gadget import ResolveGadget
    from benchmarks.misty_dual_root.gadget import blended_gadget,root_rule
    from benchmarks.misty_dual_root.contracts import contracts as check,mechanism
    from benchmarks.misty_dual_root import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    candidate=blended_gadget(ResolveGadget)
    arithmetic=check(ResolveGadget,candidate)
    toy=mechanism(ResolveGadget,candidate,plan['toyRounds'])
    calls=[]
    with patch.object(sys,'argv',[adapter.__file__,'--seed','123']),patch.object(parent,'main',lambda:calls.append(sys.argv[:])):
        adapter.main()
    assert calls==[[parent.__file__,'--seed','123']]
    with patch.object(sys,'argv',[adapter.__file__,'--dual-root-gadget']):
        try:adapter.main()
        except ValueError:pass
        else:raise AssertionError('Incomplete base accepted')
    from fow_chess.cfr import gt_cfr
    before=gt_cfr.ResolveGadget;env=dict(os.environ)
    try:
        with root_rule('dual'):
            assert gt_cfr.ResolveGadget is not before and os.environ['FOW_GADGET_SEVERITY_BOOST']=='0'
            raise RuntimeError('intentional unwind')
    except RuntimeError:pass
    assert gt_cfr.ResolveGadget is before and dict(os.environ)==env
    result=dict(passed=True,arithmetic=arithmetic,toy=toy,defaultOffDelegates=True,unwindRestores=True)
    save(out/'result.json',result)


def select(plan,out):
    base=ROOT/plan['sourceOutput'];groups=read(base/'screen-summary.json')['games'];cases=[];inventory=[]
    for opponent in plan['opponents']:
        for side in ('white','black'):
            game=[g for g in groups[opponent] if g['color']==side][1]
            path=base/game['replay'];replay=read(path)
            rows=[json.loads(l) for l in path.with_name(path.stem+'-metrics.jsonl').read_text().splitlines()]
            picked=[]
            for start in plan['selectionPlies']:
                row=next((r for r in rows if r['ply']>=start and r['source']=='search'
                    and r['error'] is None and 2<=len(r['roots'])<=32 and not r['guardIncomplete']
                    and (r.get('kingGuard') or {}).get('completed')),None)
                if row is None or row['ply'] in picked:continue
                picked.append(row['ply']);ply=row['ply'];frames=replay['frames'][:ply+1]
                own={str(i-1):f['move'] for i,f in enumerate(frames) if i>0 and (i%2==1)==(side=='white')}
                case=dict(id=f"{opponent}-{game['seed']}-{side}-{ply}",color=side,
                    observations=[f[side] for f in frames],ownMoves=own,roots=row['roots'],
                    originSnapshot=row['snapshot'],privateInputsOnly=True,
                    seed=plan['seedStart']+len(cases),originalTimedTrajectoryReproduced=False)
                cases.append(case)
            inventory.append(dict(opponent=opponent,side=side,seed=game['seed'],plies=picked))
    save(out/'cases.json',dict(cases=cases,inventory=inventory,refereeTruthIncluded=False))
    save(out/'result.json',dict(passed=True,cases=len(cases),privateInputsOnly=True))


def decision(plan,arm,feature,out):
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    done=[];manifest=read(ROOT/plan['manifest'])

    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
        import chess
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from benchmarks.misty_dual_root.gadget import root_rule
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
            # The no-boost Resolve arm is an attribution control only; it is
            # not a second candidate eligible for selection or game dispatch.
            with root_rule('resolve') if arm=='resolve' else nullcontext([]) as instances:
                move,row=c.play([],180.,2.,fixed_iterations=plan['iterations'])
            save(out/'decision.json',row);audit_decision(row,c.history.current,feature['color']);audit_idle(row)
            assert row['source']=='search' and row['error'] is None and not row['searchInterrupted']
            assert row['iterations']==plan['iterations'] and not row['guardIncomplete']
            assert row['kingGuard']['completed'] and row['decisionSeconds']<=row['budgetSeconds']+.1
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
            assert row['uci']['hardKills']==0 and move.uci() in legal
            sol=engine.last_solution;policy={m.uci():p for m,p in sol.strategy_at_root.items()}
            assert policy and abs(sum(policy.values())-1)<1e-6 and all(math.isfinite(p) and p>=0 for p in policy.values())
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy=policy,rng=repr(engine.rng.getstate()),values=row['kingGuard']['values'],risk=row['kingGuard']['counts'])
            extra=row.get('dualRootGadget')
            assert bool(extra)==(arm=='dual')
            if extra:
                assert len(extra['gadgets'])==1 and extra['gadgets'][0]['updates']==plan['iterations']
                assert sum(extra['gadgets'][0]['weights'])>0
            done.append(dict(passed=True,case=feature['id'],arm=arm,fingerprint=fingerprint,
                mechanism=extra,decisionSeconds=row['decisionSeconds'],privateInputsOnly=True,
                rerootedSavedSupport=True,originalTimedTrajectoryReproduced=False,newGames=0,strengthEvidence=False))
        finally:c.close()

    idle_adapter.main=play
    runtime=out/'runtime.json';save(runtime,dict(arms=dict(combined=dict(build=plan['build'],combined=True))))
    if arm in ('parent','resolve'):
        from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as adapter
    else:
        from benchmarks.misty_dual_root import adapter
    sys.argv=[adapter.__file__,*(['--dual-root-gadget'] if arm=='dual' else []),
        '--correctness-plan',str(runtime),'--correctness-arm','combined',*plan['baseFlags'],
        '--seed',str(feature['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1;save(out/'result.json',done[0])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','select','decision'));p.add_argument('--arm')
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.mode:
        if a.mode=='contracts':contracts(plan,a.output)
        elif a.mode=='select':select(plan,a.output)
        else:decision(plan,a.arm,read(ROOT/plan['output']/'selection/cases.json')['cases'][a.index],a.output)
        return
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        attempts=[];deadline=time.monotonic()+plan['wallSeconds']
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in read(ROOT/plan['runtimeManifest'])['hashes'].items():assert sha(ROOT/name)==digest,name
        def run(label,mode,*extra):
            verify();save(out/'progress.json',dict(status='running',active=label,attempts=attempts,checkedAt=datetime.now(timezone.utc).isoformat()))
            remaining=deadline-time.monotonic()
            assert remaining>0,'Study wall budget exhausted'
            folder=out/label
            result=run_logged([sys.executable,__file__,'--plan',a.plan.resolve(),'--mode',mode,
                '--output',folder,*extra],folder,0,timeout=min(plan['processSeconds'],remaining),slot_fd=fd)
            attempts.append(dict(label=label,**result));verify()
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3,label
            return read(folder/'result.json')
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed']
            run('contracts','contracts');run('selection','select')
            cases=read(out/'selection/cases.json')['cases'];groups=[]
            for i,case in enumerate(cases):
                arms=['parent','resolve','dual'] if i%2==0 else ['dual','resolve','parent']
                if i<2:arms.append('off')
                results={arm:run(f'case-{i}-{arm}','decision','--arm',arm,'--index',str(i)) for arm in arms}
                if i<2:assert results['parent']['fingerprint']==results['off']['fingerprint'],'Default-off parity'
                groups.append(dict(case=case['id'],results=results));save(out/'comparisons.json',groups)
            changed_policies=changed_final=activated=0
            for group in groups:
                arms=group['results'];p=arms['resolve']['fingerprint']['policy'];q=arms['dual']['fingerprint']['policy']
                changed_policies+=sum(abs(p.get(k,0)-q.get(k,0)) for k in set(p)|set(q))>1e-6
                changed_final+=arms['resolve']['fingerprint']['move']!=arms['dual']['fingerprint']['move']
                activated+=arms['dual']['mechanism']['gadgets'][0]['blendedUpdates']>0
            gate=dict(passed=len(cases)>=12 and activated>=4 and changed_policies>=2 and changed_final>=1,
                integrityPassed=True,cases=len(cases),activatedCases=activated,changedPoliciesVsNoBoostResolve=changed_policies,
                changedFinalMovesVsNoBoostResolve=changed_final,defaultOffParityCases=min(2,len(cases)),
                newGames=0,strengthEvidence=False,automaticGameLaunch=False,
                privateInputsSha256=sha(out/'selection/cases.json'))
            save(out/'gate.json',gate);save(out/'progress.json',dict(status='completed',gatePassed=gate['passed'],attempts=attempts,checkedAt=datetime.now(timezone.utc).isoformat()))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc),attempts=attempts));raise


if __name__=='__main__':main()
