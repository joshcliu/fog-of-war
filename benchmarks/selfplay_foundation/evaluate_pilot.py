"""Evaluate every preselected initial/final pilot model; never select by score.

The evaluation allocation must be included in the training protocol BEFORE
training starts. Model identities are then resolved from its completed records.
This is a no-clock learning diagnostic, not a historical-bot strength screen.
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


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,indent=2)+'\n');temp.replace(path)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=json.loads(args.plan.read_text());allocation=plan['evaluation']
    if plan['status']!='registered':raise ValueError('Evaluation needs a registered training protocol')
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise RuntimeError('Use the authorized GPU worker')
    for name in ('.compute-slot.lock','.source-slot.lock'):
        with (ROOT/'results'/name).open('a+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:pass
            else:raise RuntimeError('Missing parent lock: '+name)
    out=ROOT/allocation['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
    started=time.monotonic();progress={'status':'initializing','models':[],
        'startedAt':datetime.now(timezone.utc).isoformat(),'strengthEvidence':False}
    def checkpoint(status):
        progress.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for name,digest in plan['hashes'].items():
            if sha(ROOT/name)!=digest:raise ValueError('Changed source '+name)
    try:
        verify()
        if os.environ.get('CUDA_VISIBLE_DEVICES')!=plan['resources']['gpuUuid']:
            raise ValueError('Wrong GPU')
        if sorted(os.sched_getaffinity(0))!=plan['resources']['cpuAffinity']:raise ValueError('Wrong CPU affinity')
        frozen=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        if hashlib.sha256(frozen.encode()).hexdigest()!=plan['runtime']['freezeSha256']:
            raise ValueError('Evaluation runtime changed')
        (out/'environment.txt').write_text(frozen)
        training=ROOT/plan['output'];gate=json.loads((training/'gate.json').read_text())
        if not gate.get('passed') or not gate.get('trainingCompleted'):raise ValueError('Training pilot incomplete or failed')
        if sha(training/'protocol.json')!=sha(args.plan):raise ValueError('Protocol changed after training')
        if [r['seed'] for r in gate['seeds']]!=[r['modelSeed'] for r in plan['trainingSeeds']]:
            raise ValueError('Unexpected training seed set')
        if allocation['checkpoints']!=['initial','final']:raise ValueError('Must evaluate every initial/final checkpoint')
        save(out/'training-evidence.json',{'gateSha256':sha(training/'gate.json'),
            'allStepTargetsReached':gate['allStepTargetsReached'],'trainingPlanSha256':sha(args.plan)})
        import torch
        import numpy as np
        from research.selfplay.bot import load
        from research.selfplay.episodes import BatchAborted,state_digest
        from research.selfplay.evaluation import evaluate_rules
        torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False
        torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False
        torch.set_float32_matmul_precision('highest')
        if not torch.cuda.is_available():raise ValueError('Allocated GPU unavailable')
        torch.cuda.set_per_process_memory_fraction(plan['resources']['gpuAllocatorGiB']*1024**3/
            torch.cuda.get_device_properties(0).total_memory)
        for record in gate['seeds']:
            for version in allocation['checkpoints']:
                entry=record[version];path=ROOT/entry['path']
                if sha(path)!=entry['sha256']:raise ValueError('Changed fixed checkpoint')
                model=load(path).cuda().eval()
                if state_digest(model)!=entry['stateDigest']:raise ValueError('Checkpoint state mismatch')
                row={'trainingSeed':record['seed'],'checkpoint':version,'sha256':entry['sha256'],
                    'decisionsTrained':entry['decisions'],'opponents':{}}
                progress['models'].append(row)
                for opponent in allocation['opponents']:
                    style=opponent['style'];name=f"seed-{record['seed']}-{version}-{style}"
                    checkpoint(name)
                    if time.monotonic()-started>allocation['wallSeconds']-allocation['batchWallSeconds']:
                        raise TimeoutError('Insufficient evaluation time reserve; preserve completed allocations')
                    try:
                        result=evaluate_rules(model,opponent['seeds'],style,'cuda',
                            allocation['maxEpisodePlies'],allocation['batchWallSeconds'])
                    except BatchAborted as error:
                        save(out/(name+'-failed.json'),error.audit);raise
                    save(out/(name+'.json'),result)
                    row['opponents'][style]={k:result[k] for k in ('gameCount','points','pairedPoints','elapsedSeconds')}
                del model;torch.cuda.empty_cache()
        verify()
        differences=[];rng=np.random.default_rng(allocation['bootstrapSeed'])
        for record in gate['seeds']:
            initial,final=[r for r in progress['models'] if r['trainingSeed']==record['seed']]
            for style in initial['opponents']:
                a,b=initial['opponents'][style],final['opponents'][style]
                delta=np.asarray([y-x for x,y in zip(a['pairedPoints'],b['pairedPoints'])])
                samples=delta[rng.integers(len(delta),size=(10000,len(delta)))].mean(axis=1)
                differences.append({'trainingSeed':record['seed'],'opponent':style,
                    'initialPoints':a['points'],'finalPoints':b['points'],'gamesEach':a['gameCount'],
                    'pairedScoreDifferences':delta.tolist(),'meanPointRateChange':float(delta.mean()),
                    'paired95PercentileInterval':np.quantile(samples,[.025,.975]).tolist()})
        seed_means={str(r['seed']):float(np.mean([x['meanPointRateChange'] for x in differences
                    if x['trainingSeed']==r['seed']])) for r in gate['seeds']}
        limits=allocation['learningGate'];mean_gain=float(np.mean(list(seed_means.values())))
        learning_pass=(all(v>=limits['minEachTrainingSeedGain'] for v in seed_means.values())
            and mean_gain>=limits['minMeanGain']
            and all(x['meanPointRateChange']>=-limits['maxOpponentRegression'] for x in differences))
        save(out/'gate.json',{'passed':True,'pipelineOnly':True,'learningComparisons':differences,
            'learningSignalPassed':learning_pass,'perTrainingSeedMeanGain':seed_means,'meanGain':mean_gain,
            'learningGate':limits,'confidenceNote':'Intervals are per seed/opponent matched color-pair differences; no pooled independence or arena-strength claim.',
            'strengthEvidence':False,'selectedForSubmission':False,'elapsedSeconds':time.monotonic()-started})
        checkpoint('all fixed initial/final comparisons complete; no checkpoint selected')
    except BaseException as error:
        progress['error']=repr(error);checkpoint('failed; preserve evidence without rerolls')
        save(out/'gate.json',{'passed':False,'error':repr(error),'strengthEvidence':False});raise


if __name__=='__main__':main()
