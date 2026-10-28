"""Adaptive upward/downward search timing: engineering and eight short-clock safety games only."""
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from compute_slot import compute_slot
from sketch5_parallel import save,sha,hardware_gate,run_logged,LINUX
from run_depth_eval import verify_files,audit_pair
from run_coverage_value_study import aggregate
from adaptive_search_time.build import patch,SUPPORT,PARENT
from adaptive_search_time.audit import audit_metrics,work_summary
from referee import FowBoard,fow_moves

PLAN=ROOT/'benchmarks/plans/sketch5-adaptive-search-time-2026-10-27.json'

def main():
    plan=json.loads(PLAN.read_text());out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    progress={'startedAt':datetime.now(timezone.utc).isoformat(),'pid':os.getpid(),
        'status':'waiting for compute slot','protocolSha256':sha(PLAN),'stages':{},
        'strengthEvidence':False,'promotion':False,'automationsResumed':False}
    def checkpoint(**values):
        progress.update(values,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot('Adaptive search timing engineering and short-clock safety') as fd:
            save(out/'hardware.json',hardware_gate());deadline=time.monotonic()+plan['hardWallSeconds']
            parent_lock=json.loads((PARENT.parent/'locked-artifacts.json').read_text())
            baseline_lock=json.loads((LINUX/'locked-plan.json').read_text())
            verify_files(parent_lock);verify_files(baseline_lock)
            verify_files({'expectedFilesSha256':plan['expectedFilesSha256']})
            def execute(command,folder,timeout=180,input_text=None,allow_game_failure=False):
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError('Validation wall budget exhausted')
                result=run_logged(command,out/folder,0,timeout=min(timeout,remaining),slot_fd=fd,input_text=input_text)
                if result['returncode'] and not allow_game_failure:raise ValueError(folder+' failed; preserve attempt')
                return result
            checkpoint(status='building and regression tests')
            candidate=patch(out);pre=out/'preflight';pre.mkdir()
            binary=candidate/'reference/assets/obscuro'
            execute(['g++','-std=c++17','-O3','-DNDEBUG','-pthread',candidate/'native/obscuro.cpp','-o',binary],'preflight/build-candidate')
            for name,source in [('timing',SUPPORT/'tests.cpp'),('anytime',ROOT/'benchmarks/anytime_search/tests.cpp'),('native',candidate/'native/tests.cpp'),('aux',ROOT/'benchmarks/aux_recovery/tests.cpp')]:
                target=pre/(name+'-tests')
                execute(['g++','-std=c++17','-O2','-pthread','-I',candidate/'native',source,'-o',target],'preflight/build-'+name)
                execute([target],'preflight/check-'+name)
            for name,root in [('prior',PARENT),('candidate',candidate)]:
                command=['g++','-std=c++17','-O2','-pthread','-I',root/'native']
                if name=='candidate':command+=['-DFOW_ADAPTIVE_TIME_AVAILABLE']
                execute([*command,SUPPORT/'replay_probe.cpp','-o',pre/(name+'-replay')],'preflight/build-'+name+'-replay')
            fixture=ROOT/plan['fixture'];frames=json.loads(fixture.read_text())['frames'];parity={}
            added=lambda k:k.startswith('adaptive') or k in ('clockIncrementSeconds','clockHorizonMoves','searchTimeMode','turnBudget')
            for color in ('black','white'):
                side=color=='white';lines=[f'{int(side)} 32 16 81400001'];count=0;rows={}
                for i,frame in enumerate(frames[:-1]):
                    lines.append('observe '+frame[color])
                    if (frame['ply']%2==0)==side:
                        lines+=['solve','move '+frames[i+1]['move']];count+=1
                        if count==4:break
                for name,root,enabled in [('prior',PARENT,0),('off',candidate,0),('on',candidate,1)]:
                    probe=pre/('prior-replay' if name=='prior' else 'candidate-replay')
                    folder=f'preflight/parity-{color}-{name}'
                    execute([probe,root/'reference/assets/stockfish14',enabled],folder,180,'\n'.join(lines)+'\n')
                    rows[name]=[json.loads(line) for line in (out/folder/'stdout.txt').read_text().splitlines()]
                if any(len(x)!=4 for x in rows.values()):raise ValueError('Missing parity output')
                for name in ('off','on'):
                    for prior,new in zip(rows['prior'],rows[name]):
                        for key in set(prior)|set(new):
                            if 'Seconds' not in key and not (name=='on' and added(key)) and prior.get(key)!=new.get(key):
                                raise ValueError(f'{name} fixed-work parity failed: {key}')
                parity[color]=4
            # Existing private clock fixtures, with only the new flag enabled.
            source=(ROOT/'benchmarks/aux_recovery/controller_probe.cpp').read_text()
            source=source.replace('opt.aux_recovery=true;','opt.aux_recovery=true;opt.anytime_search=true;')
            source=source.replace('agent.options.worlds=4096;', 'agent.options.adaptive_search_time=true;agent.options.worlds=4096;')
            source=source.replace('80400001','81400001')
            controller=pre/'controller.cpp';controller.write_text(source)
            execute(['g++','-std=c++17','-O2','-pthread','-I',candidate/'native',controller,'-o',pre/'controller-probe'],'preflight/build-controller')
            clock_rows=[];checkpoint(status='private clock probes')
            for color in ('black','white'):
                side=color=='white';commands=[];target=None
                for i,frame in enumerate(frames[:-1]):
                    commands.append('observe '+frame[color])
                    if (frame['ply']%2==0)==side:
                        if frame['ply']>=20:commands.append('solve');target=frame;break
                        commands+=['warm','move '+frames[i+1]['move']]
                for clock in (180,20,2,.2):
                    for inc,mode in [(2,'mock'),(.05,'mock'),(0,'mock'),(2,'engine')]:
                        folder=f'preflight/clock-{color}-{clock}-{inc}-{mode}'
                        execute([pre/'controller-probe','-' if mode=='mock' else candidate/'reference/assets/stockfish14'],
                            folder,180,f'{int(side)} {clock} {inc}\n'+'\n'.join(commands)+'\n')
                        m=json.loads((out/folder/'stdout.txt').read_text());audit_metrics([m])
                        actual=FowBoard()
                        for frame in frames[1:target['ply']+1]:actual.push_uci(frame['move'])
                        if m['move'] not in {a.uci() for a in fow_moves(actual)}:raise ValueError('Illegal clock-probe decision')
                        clock_rows.append({'color':color,'remaining':clock,'increment':inc,'mode':mode,'metrics':m})
            save(pre/'clock-audit.json',clock_rows)
            upward=[r for r in clock_rows if r['remaining']==180 and r['increment']==2 and r['mode']=='engine']
            if len(upward)!=2 or any(r['metrics'].get('adaptiveLoopSeconds',0)<=1 or
                                     r['metrics'].get('completedLoopElapsedSeconds',0)<=1 for r in upward):
                raise ValueError('Real-engine loop did not adapt above1second for both colors')
            summary={'passed':True,'faultInjectionTests':'passed','adaptiveTimeTests':'passed','upwardRealEngineCases':len(upward),'nativeRegression':'passed','auxRecoveryRegression':'passed',
                'defaultOffParity':parity,'enabledNoDeadlineParity':parity,'clockCases':len(clock_rows),
                'candidateBinarySha256':sha(binary),'strengthEvidence':False}
            save(pre/'summary.json',summary)
            build={'binarySha256':sha(binary),'sourceSha256':{
                str(p.relative_to(candidate)):sha(p) for p in (candidate/'native').glob('*') if p.is_file()}}
            save(candidate/'linux-build.json',build);save(binary.parent/'obscuro-manifest.json',build)
            files=[PLAN,Path(__file__),*SUPPORT.glob('*')]
            files+=[p for p in candidate.rglob('*') if p.is_file() and '__pycache__' not in p.parts]
            files+=[p for p in pre.rglob('*') if p.is_file()]
            locked={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in files if p.is_file()}}
            save(out/'locked-artifacts.json',locked)
            def verify():verify_files(parent_lock);verify_files(baseline_lock);verify_files(locked)
            verify();checkpoint(status='short-clock safety',candidateBinarySha256=sha(binary))
            with (ROOT/'results/.adaptive-search-time-v1-data-claim.json').open('x') as f:
                json.dump({'output':str(out),'protocolSha256':sha(PLAN)},f)
            reports=[];games=[];spec=plan['safety'];lo,hi=spec['seedPairs']
            for seed in range(lo,hi+1):
                for color in ('black','white'):
                    verify();hardware_gate();folder=f'matches/safety-{seed}-{color}'
                    checkpoint(activeGame={'seed':seed,'color':color})
                    execution=execute([sys.executable,'-u',ROOT/'benchmarks/reference_match.py',
                        '--candidate','research','--opponent','research','--candidate-root',candidate,'--baseline-root',LINUX/'incumbent',
                        '--pairs','1','--colors',color,'--seed',seed,'--seconds','1','--worlds','4096','--opponent-worlds','256',
                        '--capacity','1000000','--retained-worlds','4096','--recovery-checkpoints','0',
                        '--base-time','5','--increment','.05','--max-plies','1000',
                        '--opponent-arg=--retained-worlds','--opponent-arg=4096',
                        '--candidate-arg=--aux-recovery','--candidate-arg=--budget-model',
                        '--candidate-arg=--model-particles','--candidate-arg=4096','--candidate-arg=--model-cap','--candidate-arg=0.25',
                        '--candidate-arg=--anytime-search','--candidate-arg=--adaptive-search-time','--output',out/folder/'game'],folder,600,allow_game_failure=True)
                    audit=audit_pair(out/folder/'game',.05,1);save(out/folder/'clock-audit.json',audit);reports.append(audit)
                    game=json.loads((out/folder/'game/summary.json').read_text())['games'][0];games.append(game)
                    total=aggregate(reports,8);total['work']=work_summary(games)
                    progress['stages']['safety']=total;checkpoint(activeGame=None)
                    if execution['returncode'] or not total['clean']:raise ValueError('Safety process/clock/forfeit failure')
                    audit_metrics(game['metrics']);verify()
                    print('safety',len(games),'/8 points',total['points'],flush=True)
            total['passesGate']=total['complete'] and total['clean'];save(out/'safety-summary.json',total)
            verify();checkpoint(status='complete; engineering and safety passed; no strength evaluation launched')
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise

if __name__=='__main__':main()
