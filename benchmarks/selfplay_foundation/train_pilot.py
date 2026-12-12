"""Two-seed self-play pilot runner; requires a separately registered protocol.

No defaults allocate games/steps or select checkpoints. Those values are frozen
after foundation throughput is measured. This runner never uploads a bot.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,data):
    temp=path.with_suffix('.tmp'); temp.write_text(json.dumps(data,indent=2)+'\n'); temp.replace(path)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    if plan['status']!='registered': raise ValueError('Cannot execute a design or draft')
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise RuntimeError('Requires the authorized Sketch5 GPU worker')
    for name in ('.compute-slot.lock','.source-slot.lock'):
        with (ROOT/'results'/name).open('a+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:pass
            else:raise RuntimeError('Missing parent lock: '+name)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
    started=time.monotonic();progress={'startedAt':datetime.now(timezone.utc).isoformat(),
        'status':'initializing','pid':os.getpid(),'seeds':[],'strengthEvidence':False}
    def checkpoint(status):
        progress.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for name,digest in plan['hashes'].items():
            if sha(ROOT/name)!=digest:raise ValueError('Changed source '+name)
    try:
        verify()
        foundation=ROOT/plan['foundation']['gate']
        if sha(foundation)!=plan['foundation']['sha256'] or not json.loads(foundation.read_text())['passed']:
            raise ValueError('Missing or changed foundation gate')
        if os.environ.get('CUDA_VISIBLE_DEVICES')!=plan['resources']['gpuUuid']:
            raise ValueError('Wrong GPU')
        if sorted(os.sched_getaffinity(0))!=plan['resources']['cpuAffinity']:
            raise ValueError('Wrong CPU affinity')
        freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        if hashlib.sha256(freeze.encode()).hexdigest()!=plan['runtime']['freezeSha256']:
            raise ValueError('Training dependencies changed')
        (out/'environment.txt').write_text(freeze)
        checkpoint('training-data contract tests')
        with (out/'contracts.stdout').open('x') as stdout,(out/'contracts.stderr').open('x') as stderr:
            result=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests',
                '-p','test_selfplay_learning.py','-v'],cwd=ROOT,stdout=stdout,stderr=stderr,timeout=600)
        save(out/'contracts.json',{'returncode':result.returncode})
        if result.returncode:raise RuntimeError('Training-data contracts failed')
        import numpy as np
        import torch
        from research.selfplay.model import Policy
        from research.selfplay.episodes import collect_complete,save_private_batch,state_digest,BatchAborted
        from research.selfplay.learner import update
        torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False
        torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False
        torch.set_float32_matmul_precision('highest')
        if not torch.cuda.is_available():raise ValueError('No allocated CUDA device')
        torch.cuda.set_per_process_memory_fraction(plan['resources']['gpuAllocatorGiB']*1024**3/
            torch.cuda.get_device_properties(0).total_memory)
        def export(path,model,updates,decisions,seed):
            if path.exists():raise ValueError('Refusing checkpoint overwrite')
            torch.save({'state':{k:v.detach().cpu() for k,v in model.state_dict().items()},
                'memorySize':model.memory_size,'trainingUpdates':updates,'trainingDecisions':decisions,
                'trainingSeed':seed,'sourcePlanSha256':sha(a.plan)},path)
            return {'path':str(path.relative_to(ROOT)),'sha256':sha(path),'updates':updates,
                    'decisions':decisions,'stateDigest':state_digest(model)}
        for spec in plan['trainingSeeds']:
            torch.manual_seed(spec['modelSeed']);rng=np.random.default_rng(spec['optimizerSeed'])
            model=Policy().cuda().eval();optimizer=torch.optim.Adam(model.parameters(),lr=plan['training']['learningRate'])
            folder=out/f"seed-{spec['modelSeed']}";folder.mkdir()
            record={'seed':spec['modelSeed'],'games':0,'decisions':0,'updates':0,'checkpoints':[],
                    'trainingOnly':True,'terminationReasons':{}}
            progress['seeds'].append(record)
            record['initial']=export(folder/'initial.pt',model,0,0,spec['modelSeed'])
            seed_start=time.monotonic();checkpoint('collecting complete self-play batches')
            thresholds=list(plan['training']['checkpointDecisions'])
            next_seed=spec['gameSeedStart']
            while record['decisions']<plan['training']['targetDecisions']:
                verify()
                remaining=plan['training']['wallSecondsPerSeed']-(time.monotonic()-seed_start)
                if remaining<plan['training']['batchWallSeconds']+plan['training']['updateReserveSeconds']:
                    record['stopReason']='Registered time reserve; latest complete update retained';break
                if time.monotonic()-started>plan['wallSeconds']-plan['training']['batchWallSeconds']-plan['training']['updateReserveSeconds']:
                    record['stopReason']='Overall registered time reserve';break
                update_index=record['updates']+1;batch_dir=folder/f'batch-{update_index:05d}';batch_dir.mkdir()
                seeds=list(range(next_seed,next_seed+plan['training']['gamesPerBatch']));next_seed+=len(seeds)
                if seeds[-1]>spec['gameSeedEnd']:raise RuntimeError('Registered training seed range exhausted')
                save(batch_dir/'request.json',{'gameSeeds':seeds,'behaviorDigest':state_digest(model)})
                checkpoint(f"seed{spec['modelSeed']} collecting batch{update_index}")
                try:
                    episodes,report=collect_complete(model,seeds,'cuda',plan['training']['maxEpisodePlies'],
                        plan['training']['batchWallSeconds'])
                except BatchAborted as error:
                    save(batch_dir/'failed-collection.json',error.audit);raise
                save(batch_dir/'collection.json',report)
                save_private_batch(batch_dir/'private-histories.npz',episodes)
                checkpoint(f"seed{spec['modelSeed']} optimizing batch{update_index}")
                update_start=time.monotonic()
                learning=update(model,optimizer,episodes,report['behaviorDigest'],rng,'cuda',
                    epochs=plan['training']['epochs'],batch_players=plan['training']['batchPlayers'],
                    lam=plan['training']['lambda'],clip=plan['training']['clip'],
                    entropy_weight=plan['training']['entropyWeight'],max_kl=plan['training']['maxKl'])
                learning['seconds']=time.monotonic()-update_start;save(batch_dir/'update.json',learning)
                if learning['optimizerSteps']==0:raise ValueError('No optimizer step applied')
                record['updates']+=1;record['games']+=len(seeds);record['decisions']+=report['decisions']
                for game in report['games']:
                    reason=game['terminal'][1];record['terminationReasons'][reason]=record['terminationReasons'].get(reason,0)+1
                reached=[n for n in thresholds if n<=record['decisions']]
                if reached:
                    entry=export(folder/f"checkpoint-{record['decisions']:09d}.pt",model,record['updates'],record['decisions'],spec['modelSeed'])
                    entry['crossedDecisionThresholds']=reached;record['checkpoints'].append(entry)
                    thresholds=[n for n in thresholds if n not in reached]
                record['lastBatch']={'collectionSeconds':report['elapsedSeconds'],'updateSeconds':learning['seconds'],
                    'decisions':report['decisions'],'optimizerSteps':learning['optimizerSteps'],
                    'behaviorAudit':learning['behaviorAudit'],'klStopped':learning['klStopped']}
                del episodes
                checkpoint(f"seed{spec['modelSeed']} completed update{record['updates']}")
            record['final']=export(folder/'final.pt',model,record['updates'],record['decisions'],spec['modelSeed'])
            if record['updates']==0:
                raise RuntimeError('No completed training update for this seed; pilot did not run')
            record['targetReached']=record['decisions']>=plan['training']['targetDecisions']
            record['elapsedSeconds']=time.monotonic()-seed_start
            save(folder/'summary.json',record)
            del optimizer,model;torch.cuda.empty_cache()
        verify()
        # No quality gate from self-play scores. All final checkpoints are handed
        # to a separately frozen held-out evaluation; neither is chosen by wins.
        save(out/'gate.json',{'passed':True,'pipelineOnly':True,'trainingCompleted':True,
            'allStepTargetsReached':all(s['targetReached'] for s in progress['seeds']),
            'strengthEvidence':False,'selectedForSubmission':False,'seeds':progress['seeds'],
            'elapsedSeconds':time.monotonic()-started})
        checkpoint('training pilot finished; held-out evaluation required')
    except BaseException as error:
        progress['error']=repr(error);checkpoint('failed; preserve partial evidence and stop')
        save(out/'gate.json',{'passed':False,'error':repr(error),'strengthEvidence':False});raise


if __name__=='__main__':main()
