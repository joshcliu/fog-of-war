"""One bounded incumbent-based residual pilot under Sketch5 parent locks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks'),str(ROOT/'vendor/mit-starter')]
from sketch5_parallel import hardware_gate,run_logged,save,sha,LANES
from run_depth_eval import verify_files,audit_pair
OUT=ROOT/'results/sketch5-residual-attacker-2026-10-26'
PLAN=ROOT/'benchmarks/plans/sketch5-residual-attacker-2026-10-26.json'


def main():
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise ValueError('Sketch5 GPU parent locks required')
    OUT.mkdir(exist_ok=False)
    started=time.time();plan=json.loads(PLAN.read_text())
    progress={'startedAt':datetime.now(timezone.utc).isoformat(),'pid':os.getpid(),'promotion':False,
        'trainingGames':0,'trainingPoints':0.,'trainingStrengthEvidence':False,'stages':{}}
    paths=[PLAN,Path(__file__),ROOT/'tests/test_residual_attacker.py',ROOT/'scripts/remote_worker.py',
        ROOT/'benchmarks/run_depth_eval.py',ROOT/'benchmarks/run_clock_smoke.py',ROOT/'benchmarks/sketch5_parallel.py',
        ROOT/'benchmarks/time_management/replay_probe.cpp']
    paths+=list((ROOT/'research/residual_attacker').glob('*.py'))+list((ROOT/'benchmarks/residual_attacker').glob('*.py'))
    paths+=list((ROOT/'vendor/mit-starter').glob('*.py'))
    sources={'expectedFilesSha256':{str(p.relative_to(ROOT)):sha(p) for p in paths}}
    save(OUT/'source-manifest.json',sources)
    for p in paths:
        target=OUT/'source'/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
    frozen=json.loads((ROOT/'results/sketch5-2026-10-25/locked-plan.json').read_text())
    def verify():verify_files(sources);verify_files(frozen)
    def checkpoint(**kwargs):
        progress.update(kwargs,checkedAt=datetime.now(timezone.utc).isoformat());save(OUT/'progress.json',progress)
        print(json.dumps(kwargs),flush=True)
    try:
        verify();save(OUT/'hardware.json',hardware_gate())
        environment=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        (OUT/'environment.txt').write_text(environment)
        if environment!=(ROOT/'results/sketch5-attacker-2026-10-26/environment.txt').read_text():
            raise ValueError('Preserved training environment changed')
        checkpoint(status='building isolated incumbent adapter')
        from residual_attacker.build import build
        snapshot=build(OUT)
        import numpy as np
        import torch
        torch.set_num_threads(2);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
        torch.set_float32_matmul_precision('highest')
        if not torch.cuda.is_available():raise ValueError('Registered GPU unavailable')
        torch.cuda.set_per_process_memory_fraction(8*1024**3/torch.cuda.get_device_properties(0).total_memory,0)
        save(OUT/'cuda.json',{'torch':torch.__version__,'cuda':torch.version.cuda,'device':torch.cuda.get_device_name(0),
            'visibleDevice':os.environ.get('CUDA_VISIBLE_DEVICES'),'tf32':False,'allocatorLimitGiB':8})
        checkpoint(status='native commit and private-feature preflight')
        tests=run_logged([sys.executable,'-m','unittest','discover','-s','tests','-p','test_residual_attacker.py','-v'],
                         OUT/'tests',0,timeout=300)
        if tests['returncode']:raise ValueError('Residual regression tests failed')
        from residual_attacker.preflight import run as preflight
        report=preflight(OUT,snapshot)
        sources['expectedFilesSha256'].update({str(p.relative_to(ROOT)):sha(p) for p in snapshot.rglob('*') if p.is_file()})
        save(OUT/'artifact-manifest.json',sources)
        from research.residual_attacker.policy import Policy,batch
        from research.residual_attacker.train import advantages,update,save_model,replay_rows
        from research.residual_attacker.bridge import native_command
        from referee import run_match
        torch.manual_seed(798028);model=Policy().cuda();optimizer=torch.optim.Adam(model.parameters(),lr=1e-4)
        rng=np.random.default_rng(798028);current=OUT/'initial.pt';save_model(current,model)
        initial_hash=sha(current);updates=[]
        checkpoint(status='preflight passed; collecting incumbent-based training',preflight=report)

        def collect(model_path,jobs,stage):
            verify();records=[];all_rows=[]
            for offset in range(0,len(jobs),4):
                with ThreadPoolExecutor(max_workers=4) as pool:
                    futures=[]
                    for lane,(seed,color) in enumerate(jobs[offset:offset+4]):
                        folder=OUT/stage/f'{seed}-{color}'
                        command=['env','CUDA_VISIBLE_DEVICES=',sys.executable,'-m','research.residual_attacker.rollout',
                            '--model',str(model_path),'--seed',str(seed),'--color',color,'--output',str(folder/'game')]
                        futures.append(pool.submit(run_logged,command,folder,lane,timeout=1800))
                    results=[f.result() for f in futures]
                    if any(r['returncode'] for r in results):raise ValueError('Simulation failure; preserve whole batch without reroll')
            model.eval()
            for seed,color in jobs:
                folder=OUT/stage/f'{seed}-{color}'/'game'
                replay=json.loads((folder/'replay.json').read_text())
                trace=[json.loads(l) for l in (folder/'candidate/decisions.jsonl').read_text().splitlines()]
                if replay.get('failure') or replay['result']=='*':raise ValueError('Invalid trajectory')
                rows=replay_rows(replay,color=='white',trace)
                error=0.
                # Audit every active behavior probability before learning. Disabled
                # emergency decisions have deterministic baseline probability one.
                active=[r for r in rows if r['enabled']]
                with torch.no_grad():
                    for start in range(0,len(active),128):
                        part=active[start:start+128];logits,_=model(*batch(part,'cuda'))
                        diff=[abs(float(logits.log_softmax(-1)[i,r['selected']])-r['logprob']) for i,r in enumerate(part)]
                        error=max(error,max(diff,default=0.))
                if error>3e-4:raise ValueError('Behavior-policy numerical audit failed')
                reward=0 if replay['result']=='1/2-1/2' else 1 if (replay['result']=='1-0')==(color=='white') else -1
                advantages(rows,reward);all_rows+=rows
                records.append({'seed':seed,'color':color,'score':(reward+1)/2,'result':replay['result'],
                    'plies':len(replay['frames'])-1,'overrides':sum(r['move']!=r['offer']['baseline'] for r in trace),
                    'eligible':sum(len(r['moves'])>1 for r in trace),'fallbacks':sum(r['offer']['fallback'] for r in trace),
                    'maxLogprobError':error,'replay':str((folder/'replay.json').relative_to(ROOT)),
                    'modelSha256':sha(model_path),'strengthEvidence':False})
            verify();return all_rows,records

        for step in range(16):
            if time.time()-started>2.5*3600:break
            jobs=[(73001+step*4+p,color) for p in range(4) for color in ('white','black')]
            checkpoint(status='collecting training games',activeUpdate=step+1,model=str(current.relative_to(ROOT)))
            rows,records=collect(current,jobs,'training')
            update_report=update(model,optimizer,rows,rng)
            current=OUT/f'update-{step+1:02d}.pt';save_model(current,model)
            update_report.update(update=step+1,games=records,modelSha256=sha(current),trainingOnly=True)
            updates.append(update_report)
            save(OUT/'training-summary.json',{'updates':updates,'games':8*len(updates),
                'points':sum(g['score'] for u in updates for g in u['games']),'strengthEvidence':False})
            checkpoint(status='training update complete',updates=len(updates),trainingGames=8*len(updates),
                trainingPoints=sum(g['score'] for u in updates for g in u['games']),lastUpdate=update_report)
        if len(updates)<2:
            checkpoint(status='complete; fewer than two updates; inconclusive; no games');return
        final=OUT/'final.pt';save_model(final,model);final_hash=sha(final)
        save(OUT/'selection.json',{'model':str(final.relative_to(ROOT)),'sha256':final_hash,'updates':len(updates),
            'rule':'Latest completed update; selection fixed before held-out validation or strength games','promotion':False})
        checkpoint(status='model frozen; held-out private-history validation',finalModelSha256=final_hash)
        _,validation=collect(final,[(73101+p,c) for p in range(4) for c in ('white','black')],'validation')
        valid=sum(g['eligible'] for g in validation)>0 and sum(g['overrides'] for g in validation)>0
        save(OUT/'validation-summary.json',{'games':validation,'passesGate':valid,'strengthEvidence':False,
            'outcomesUsedForSelection':False,'split':'Entire fresh seed pairs; no training overlap'})
        if not valid:
            checkpoint(status='complete; held-out mechanism gate failed; no strength games');return
        del model,optimizer,rows;torch.cuda.empty_cache();os.sched_setaffinity(0,LANES[0])
        def evaluation(stage,model_path,seed,color,base,increment):
            verify()
            if sha(final)!=final_hash or sha(OUT/'initial.pt')!=initial_hash:raise ValueError('Frozen model changed')
            folder=OUT/'evaluation'/stage/f'{seed}-{color}';folder.mkdir(parents=True,exist_ok=False)
            candidate=['env','CUDA_VISIBLE_DEVICES=',sys.executable,'-m','research.residual_attacker.bridge',
                '--model',str(model_path),'--seed',str(seed),'--output',str(folder/'candidate')]
            opponent=native_command(seed,folder/f'{seed}-{color}-opponent-metrics.jsonl')
            white,black=(candidate,opponent) if color=='white' else (opponent,candidate)
            replay=run_match(white,black,base,increment,match_id=f'{stage}-{seed}-{color}',
                white_name='residual' if color=='white' else 'incumbent',black_name='incumbent' if color=='white' else 'residual',max_plies=1000)
            filename=f'{seed}-{color}.json';save(folder/filename,replay)
            metrics_path=folder/'candidate/metrics.jsonl'
            metrics=[json.loads(l) for l in metrics_path.read_text().splitlines()] if metrics_path.exists() else []
            score=.5 if replay['result']=='1/2-1/2' else float((replay['result']=='1-0')==(color=='white')) if replay['result']!='*' else 0.
            game={'seed':seed,'color':color,'score':score,'result':replay['result'],'reason':replay['reason'],
                'failure':replay.get('failedSide'),'replay':filename,'metrics':metrics,'modelSha256':sha(model_path)}
            save(folder/'summary.json',{'games':[game]});report=audit_pair(folder,increment,1);save(folder/'audit.json',report)
            summary=progress['stages'].setdefault(stage,{'games':0,'points':0.,'wins':0,'draws':0,'losses':0,
                'candidateForfeits':0,'opponentForfeits':0,'clockAnomalies':[],'overrides':0,'fallbacks':0})
            for k in ('games','points','wins','draws','losses','candidateForfeits','opponentForfeits'):summary[k]+=report[k]
            summary['clockAnomalies']+=report['clockAnomalies']
            summary['overrides']+=sum(m['residualOverride'] for m in metrics);summary['fallbacks']+=sum(m['fallback'] for m in metrics)
            checkpoint(status=stage,activeGame=None)
            if report['candidateForfeits'] or report['opponentForfeits'] or report['clockAnomalies']:
                raise ValueError('Evaluation integrity failure; count and stop, no reroll')
            verify()
        for stage,count,start,base,increment,model_path in [
            ('untrained-control',8,73201,180,2,OUT/'initial.pt'),('safety',8,73301,5,.05,final),('screen',24,73401,180,2,final)]:
            for seed in range(start,start+count//2):
                for color in ('white','black'):
                    if time.time()-started>5.5*3600:
                        checkpoint(status='runtime cap; evaluation partial and inconclusive');return
                    checkpoint(status=stage,activeGame=f'{seed}-{color}')
                    evaluation(stage,model_path,seed,color,base,increment)
            progress['stages'][stage]['complete']=True;checkpoint()
        screen=progress['stages']['screen'];screen['passesGate']=screen['points']>=15
        save(OUT/'screen-summary.json',screen)
        checkpoint(status='complete; '+('screen passed; fresh confirmation required' if screen['passesGate'] else 'screen failed'),promotion=False)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error));raise


if __name__=='__main__':main()
