"""Isolated Linux build, exact native controls, and private fixed-work comparisons."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.sketch5_parallel import run_logged,save,sha,hardware_gate
from benchmarks.host_admission import HostAdmission


def read(path):return json.loads(Path(path).read_text())


def contracts(plan,out):
    from benchmarks.misty_capture_expansion import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter as parent
    calls=[]
    with patch.object(sys,'argv',[adapter.__file__,'--seed','123']),patch.object(parent,'main',lambda:calls.append(sys.argv[:])):
        adapter.main()
    assert calls==[[parent.__file__,'--seed','123']]
    with patch.object(sys,'argv',[adapter.__file__,'--capture-expansion']):
        try:adapter.main()
        except ValueError:pass
        else:raise AssertionError('Incomplete parent accepted')
    save(out/'result.json',dict(passed=True,defaultOffDelegates=True,incompleteParentRejected=True))


def select(plan,out):
    base=ROOT/plan['sourceOutput'];groups=read(base/'screen-summary.json')['games'];cases=[];inventory=[]
    for opponent in plan['opponents']:
        for side in ('white','black'):
            games=sorted((g for g in groups[opponent] if g['color']==side),key=lambda g:g['seed'])
            game=games[plan['gameOrdinal']-1]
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
                cases.append(dict(id=f"{opponent}-{game['seed']}-{side}-{ply}",color=side,
                    observations=[f[side] for f in frames],ownMoves=own,roots=row['roots'],
                    originSnapshot=row['snapshot'],privateInputsOnly=True,
                    seed=plan['seedStart']+len(cases),originalTimedTrajectoryReproduced=False))
            inventory.append(dict(opponent=opponent,side=side,seed=game['seed'],plies=picked))
    save(out/'cases.json',dict(cases=cases,inventory=inventory,refereeTruthIncluded=False))
    save(out/'result.json',dict(passed=True,cases=len(cases),privateInputsOnly=True))


def decision(plan,arm,feature,out):
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    manifest=read(ROOT/plan['manifest']);done=[]
    build=plan['parentBuild'] if arm=='parent' else plan['build']
    def play():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'],enabled=True)
        assert os.environ['FOW_EQ_SEED_ONCE']==os.environ['FOW_EQ_CF_REACH']=='1'
        assert (os.environ.get('FOW_CAPTURE_EXPANSION')=='1')==(arm=='on')
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from benchmarks.misty_idle_budget.match import audit_idle
        from referee import FowBoard,observation,fow_moves
        side=feature['color']=='white';c=Controller(side,feature['seed']);captures=[];selections=[]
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
            wrap=runtime.wrap_eq;get=runtime.EqProxy.__getattr__
            def capture(e):
                result=wrap(e);captures.append(result.engine if isinstance(result,runtime.EqProxy) else result)
                return result
            def traced_get(proxy,name):
                fn=get(proxy,name)
                if name!='select_leaf':return fn
                def traced(*args,**kw):
                    value=fn(*args,**kw);selections.append([*args,value]);return value
                return traced
            with patch.object(runtime,'wrap_eq',capture),patch.object(runtime.EqProxy,'__getattr__',traced_get):
                move,row=c.play([],180.,2.,fixed_iterations=plan['iterations'])
            save(out/'decision.json',row);audit_decision(row,c.history.current,feature['color']);audit_idle(row)
            assert row['source']=='search' and row['error'] is None and not row['searchInterrupted']
            assert row['iterations']==plan['iterations'] and not row['guardIncomplete']
            assert row['kingGuard']['completed'] and row['decisionSeconds']<=row['budgetSeconds']+.1
            assert row['budgetSeconds']==runtime.budget(180.,2.)
            assert row['snapshot']==before['snapshot'] and c.enum.rescue_end is None
            assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
            assert row['uci']['hardKills']==0 and move.uci() in legal
            assert row['treeNodes']<=8192 and len(row['roots'])<=32
            assert row['catastropheShortcircuit']['enabled']
            sol=engine.last_solution;policy={m.uci():p for m,p in sol.strategy_at_root.items()}
            assert policy and abs(sum(policy.values())-1)<1e-6 and all(math.isfinite(p) and p>=0 for p in policy.values())
            summaries=[e.capture_probe_summary() for e in captures] if arm!='parent' else []
            if arm=='off':assert summaries and all(s==(False,0,0) for s in summaries)
            if arm=='on':assert summaries and all(s[0] and 0<=s[2]<=s[1] for s in summaries)
            fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
            fingerprint.update(policy=policy,rng=repr(engine.rng.getstate()),values=row['kingGuard']['values'],
                risk=row['kingGuard']['counts'],selections=selections)
            done.append(dict(passed=True,case=feature['id'],arm=arm,before=before,fingerprint=fingerprint,
                captureExpansion=summaries,decisionSeconds=row['decisionSeconds'],privateInputsOnly=True,
                rerootedSavedSupport=True,originalTimedTrajectoryReproduced=False,newGames=0,strengthEvidence=False))
        finally:c.close()
    idle_adapter.main=play
    runtime=out/'runtime.json';save(runtime,dict(arms=dict(combined=dict(build=build,combined=True))))
    from benchmarks.misty_capture_expansion import adapter
    sys.argv=[adapter.__file__,*(['--capture-expansion'] if arm=='on' else []),
        '--correctness-plan',str(runtime),'--correctness-arm','combined',*plan['baseFlags'],
        '--seed',str(feature['seed']),'--stockfish',manifest['stockfish']]
    adapter.main();assert len(done)==1;save(out/'result.json',done[0])


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','select','native','decision'));p.add_argument('--arm')
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path);a=p.parse_args();plan=read(a.plan)
    if a.mode:
        if a.mode=='contracts':contracts(plan,a.output)
        elif a.mode=='select':select(plan,a.output)
        elif a.mode=='native':
            from benchmarks.misty_capture_expansion.checks import run
            build=ROOT/(plan['parentBuild'] if a.arm=='original' else plan['build'])
            save(a.output/'result.json',run(build,a.arm,plan['nativeSeed']))
        else:decision(plan,a.arm,read(ROOT/plan['output']/'selection/cases.json')['cases'][a.index],a.output)
        return
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        attempts=[];deadline=time.monotonic()+plan['wallSeconds'];pins={}
        def record(**kw):
            save(out/'progress.json',dict(attempts=attempts,checkedAt=datetime.now(timezone.utc).isoformat(),**kw))
        def verify():
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in read(ROOT/plan['runtimeManifest'])['hashes'].items():assert sha(ROOT/name)==digest,name
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
        admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
        def execute(label,command,seconds):
            verify();record(status='waiting for host readiness',pending=label)
            current=admission.sample();limits=plan['hostAdmission']
            if (current['load1']>os.cpu_count()*limits['maximumLoadPerLogicalCPU']
                or current['cpuPressure']>limits['maximumCpuPressureAvg10']
                or current['memoryPressure']>limits['maximumMemoryFullAvg10']):
                admission.wait(label)
            save(out/'host-samples'/(label+'.json'),current)
            remaining=deadline-time.monotonic();assert remaining>0,'Wall budget exhausted'
            record(status='running',active=label)
            result=run_logged(command,out/label,0,timeout=min(seconds,remaining),slot_fd=fd)
            attempts.append(dict(label=label,**result));verify();record(status='between processes',active=None)
            assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3,label
            return out/label
        manifest=read(ROOT/plan['manifest']);python=Path(manifest['python'])
        def run(label,mode,*extra):
            folder=execute(label,[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,
                __file__,'--plan',a.plan.resolve(),'--mode',mode,'--output',out/label,*extra],plan['processSeconds'])
            return read(folder/'result.json')
        try:
            verify();assert read(ROOT/plan['prerequisite'])['passed'];save(out/'hardware.json',hardware_gate())
            admission.wait('startup')
            for name in plan['hashes']:
                if name.startswith('benchmarks/'):
                    dest=out/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            from benchmarks.misty_capture_expansion.patch import patch as native_patch,python_hook
            build=ROOT/plan['build'];build.mkdir(parents=True,exist_ok=False)
            source=ROOT/plan['parentBuild']/'source'
            shutil.copytree(source,build/'source',ignore=shutil.ignore_patterns('__pycache__','target','*.pyc'))
            lib=build/'source/fow_rust/src/lib.rs';lib.write_text(native_patch(lib.read_text()))
            driver=build/'source/src/fow_chess/cfr/gt_cfr.py';driver.write_text(python_hook(driver.read_text()))
            changed=sorted(str(f.relative_to(build/'source')) for f in (build/'source').rglob('*')
                if f.is_file() and f.read_bytes()!=(source/f.relative_to(build/'source')).read_bytes())
            assert changed==['fow_rust/src/lib.rs','src/fow_chess/cfr/gt_cfr.py']
            toolchain=ROOT/'.build/misty-5ba2c31-v1'
            env=['env',f'CARGO_HOME={toolchain}/cargo',f'RUSTUP_HOME={toolchain}/rustup',
                'CARGO_BUILD_JOBS=2','RAYON_NUM_THREADS=4','OPENBLAS_NUM_THREADS=1','MALLOC_ARENA_MAX=2',
                f'CARGO_TARGET_DIR={build}/target',f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
            execute('build',[*env,python.parent/'maturin','build','--release','--locked','--offline',
                '--manifest-path',build/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',build/'wheels'],plan['buildSeconds'])
            wheels=list((build/'wheels').glob('*.whl'));assert len(wheels)==1
            with zipfile.ZipFile(wheels[0]) as z:
                for item in z.infolist():
                    if item.is_dir():continue
                    dest=build/'native'/item.filename;assert dest.resolve().is_relative_to((build/'native').resolve())
                    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(item))
            assert len(list((build/'native').rglob('*.so')))==1
            pins={str(f.relative_to(ROOT)):sha(f) for folder in (build/'source',build/'native')
                for f in folder.rglob('*') if f.is_file() and '__pycache__' not in f.parts}
            save(out/'manifest.json',dict(hashes=pins,changedSourceFiles=changed,defaultEnabled=False,python=str(python),stockfish=manifest['stockfish']))
            run('contracts','contracts')
            native={arm:run('native-'+arm,'native','--arm',arm) for arm in ('original','off','on')}
            for key in ('cases','solver','seedOnce','castling'):assert native['original'][key]==native['off'][key],key
            for key in ('solver','seedOnce','castling'):assert native['original'][key]==native['on'][key],key
            assert all(a['ordinaryExploration']==b['ordinaryExploration'] for a,b in zip(native['original']['cases'],native['on']['cases']))
            assert sum(c['forced'] for c in native['on']['cases'])>0
            save(out/'native-gate.json',dict(passed=True,defaultOffParity=True,exactRngOracle=True,combinedCorrectnessPreserved=True))
            run('selection','select');cases=read(out/'selection/cases.json')['cases'];groups=[]
            for i,case in enumerate(cases):
                arms=['parent','on'] if i%2==0 else ['on','parent']
                if i<2:arms.append('off')
                results={arm:run(f'case-{i}-{arm}','decision','--arm',arm,'--index',str(i)) for arm in arms}
                assert all(r['before']==results['parent']['before'] for r in results.values())
                assert all(r['fingerprint']['roots']==results['parent']['fingerprint']['roots'] for r in results.values())
                if i<2:assert results['parent']['fingerprint']==results['off']['fingerprint'],'Default-off parity'
                groups.append(dict(case=case['id'],results=results));save(out/'comparisons.json',groups)
            changed_policies=changed_final=activated=0
            for group in groups:
                arms=group['results'];p=arms['parent']['fingerprint']['policy'];q=arms['on']['fingerprint']['policy']
                changed_policies+=sum(abs(p.get(k,0)-q.get(k,0)) for k in set(p)|set(q))>1e-6
                changed_final+=arms['parent']['fingerprint']['move']!=arms['on']['fingerprint']['move']
                activated+=sum(s[2] for s in arms['on']['captureExpansion'])>0
            gate=dict(passed=len(cases)>=12 and activated>=4 and changed_policies>=2 and changed_final>=1,
                integrityPassed=True,cases=len(cases),activatedCases=activated,changedPolicies=changed_policies,
                changedFinalMoves=changed_final,defaultOffParityCases=min(2,len(cases)),newGames=0,
                strengthEvidence=False,automaticGameLaunch=False,privateInputsSha256=sha(out/'selection/cases.json'))
            save(out/'gate.json',gate);record(status='completed',gatePassed=gate['passed'])
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc),attempts=attempts));record(status='failed; review required',error=repr(exc));raise


if __name__=='__main__':main()
