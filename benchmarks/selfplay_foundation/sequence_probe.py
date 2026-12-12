"""Frozen-data output/gradient/update parity and paired training throughput.

Never changes a live model or uses a held-out strength game for tuning. All
diagnostic optimizer steps are on disposable copies of the pinned checkpoints.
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
import types

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');tmp.replace(path)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    if plan['status']!='registered':raise ValueError('Refusing unregistered design')
    if not plan['cases'] or plan['orders']!=[['baseline','batched'],['batched','baseline']]:
        raise ValueError('Need nonempty fixed cases and both paired timing orders')
    if os.uname().nodename!='sketch5.csail.mit.edu' or os.environ.get('FOW_GPU_PILOT')!='1':
        raise RuntimeError('Use registered GPU worker')
    for name in ('.source-slot.lock','.compute-slot.lock'):
        with (ROOT/'results'/name).open('a+') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:pass
            else:raise RuntimeError('Required parent lock absent '+name)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
    started=time.monotonic();progress={'status':'initializing','cases':[],
        'startedAt':datetime.now(timezone.utc).isoformat(),'strengthEvidence':False}
    def checkpoint(status):
        progress.update(status=status,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',progress)
    def verify():
        for f,h in plan['hashes'].items():
            if sha(ROOT/f)!=h:raise ValueError('Changed input '+f)
    try:
        verify()
        preceding=ROOT/plan['precedingStudy']['output']
        state=json.loads((ROOT/'results/remote-jobs'/plan['precedingStudy']['jobId']/'state.json').read_text())
        if state.get('status') not in ('completed','failed'):raise ValueError('Preceding worker not terminal')
        review=json.loads((ROOT/plan['precedingStudy']['review']).read_text())
        if not review.get('passed') or review['jobId']!=plan['precedingStudy']['jobId']:
            raise ValueError('Preceding study lacks a passing terminal integrity review')
        # A failed strength/learning gate is not a reason to reroll that study.
        # This is an independent fixed-data compute diagnostic, reviewed first.
        save(out/'preceding-status.json',{'stateSha256':sha(ROOT/'results/remote-jobs'/plan['precedingStudy']['jobId']/'state.json'),
            'progressSha256':sha(preceding/'progress.json'),'status':state['status']})
        if os.environ.get('CUDA_VISIBLE_DEVICES')!=plan['resources']['gpuUuid']:raise ValueError('Wrong GPU')
        if sorted(os.sched_getaffinity(0))!=plan['resources']['cpuAffinity']:raise ValueError('Wrong CPU affinity')
        freeze=subprocess.check_output([str(ROOT/'.tools/bin/uv'),'pip','freeze','--python',sys.executable],text=True)
        if hashlib.sha256(freeze.encode()).hexdigest()!=plan['runtime']['freezeSha256']:raise ValueError('Runtime changed')
        (out/'environment.txt').write_text(freeze)
        import numpy as np
        import torch
        from research.selfplay.bot import load
        from research.selfplay.episodes import PlayerEpisode,state_digest
        from research.selfplay.learner import replay,audit_behavior,update
        from research.selfplay.optimization import ppo_loss
        from research.selfplay.returns import advantages
        from research.selfplay.sequence_batched import sequence_batched
        torch.set_num_threads(1);torch.backends.cuda.matmul.allow_tf32=False
        torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False
        torch.set_float32_matmul_precision('highest')
        if not torch.cuda.is_available():raise ValueError('CUDA required; no skipped GPU contract')
        torch.cuda.set_per_process_memory_fraction(plan['resources']['gpuAllocatorGiB']*1024**3/
            torch.cuda.get_device_properties(0).total_memory)
        checkpoint('sequence contracts')
        with (out/'contracts.stdout').open('x') as stdout,(out/'contracts.stderr').open('x') as stderr:
            completed=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests',
                '-p','test_selfplay_sequence_batched.py','-v'],cwd=ROOT,stdout=stdout,stderr=stderr,timeout=180)
        if completed.returncode:raise RuntimeError('Sequence contracts failed')
        def model_for(path,variant):
            model=load(ROOT/path).cuda().eval()
            if variant=='batched':model.sequence=types.MethodType(sequence_batched,model)
            elif variant!='baseline':raise ValueError('Unknown sequence variant')
            return model
        def episodes_from(path):
            episodes=[]
            with np.load(ROOT/path,allow_pickle=False) as arrays:
                indices=sorted(int(k[1:-9]) for k in arrays.files if k.endswith('_metadata'))
                if indices!=list(range(len(indices))):raise ValueError('Missing player archive entry')
                for i in indices:
                    prefix=f'p{i}_';seed,side,reward=arrays[prefix+'metadata']
                    lengths=arrays[prefix+'action_lengths'];flat=arrays[prefix+'actions']
                    if lengths.sum()!=len(flat):raise ValueError('Action archive mismatch')
                    cuts=np.cumsum(lengths)[:-1];actions=tuple(np.split(flat,cuts))
                    episode=PlayerEpisode(int(seed),bool(side),arrays[prefix+'features'],
                        arrays[prefix+'steps'],actions,arrays[prefix+'selected'],arrays[prefix+'logprob'],
                        arrays[prefix+'values'],float(reward));episode.validate();episodes.append(episode)
            return episodes
        def compare_predictions(a,b,episodes):
            maximum={'logprob':0.,'value':0.}
            with torch.no_grad():
                for offset in range(0,len(episodes),plan['batchPlayers']):
                    group=episodes[offset:offset+plan['batchPlayers']]
                    la,va,sa=replay(a,group,'cuda');lb,vb,sb=replay(b,group,'cuda')
                    if not torch.equal(sa,sb):raise ValueError('Different selected actions')
                    valid=torch.isfinite(la)
                    if not torch.equal(valid,torch.isfinite(lb)):raise ValueError('Different action masks')
                    maximum['logprob']=max(maximum['logprob'],float((la.log_softmax(-1)[valid]-lb.log_softmax(-1)[valid]).abs().max()))
                    maximum['value']=max(maximum['value'],float((va-vb).abs().max()))
            return maximum
        for case in plan['cases']:
            checkpoint('parity '+case['name']);data=episodes_from(case['privateArchive'])
            collection=json.loads((ROOT/case['collection']).read_text());expected=collection['behaviorDigest']
            if len(data)!=2*len(collection['games']):raise ValueError('Incomplete private batch')
            expected_players=sorted((g['seed'],side) for g in collection['games'] for side in (False,True))
            if sorted((e.seed,e.side) for e in data)!=expected_players:
                raise ValueError('Private archive and game ledger disagree')
            row={'name':case['name'],'players':len(data),'decisions':sum(len(e.selected) for e in data)}
            progress['cases'].append(row)
            a=model_for(case['checkpoint'],'baseline');b=model_for(case['checkpoint'],'batched')
            if state_digest(a)!=expected or state_digest(b)!=expected:raise ValueError('Wrong behavior weights')
            row['baselineReplay']=audit_behavior(a,data,expected,'cuda')
            row['batchedReplay']=audit_behavior(b,data,expected,'cuda')
            row['preUpdateParity']=compare_predictions(a,b,data)
            if max(row['preUpdateParity'].values())>plan['gates']['maxForwardError']:raise ValueError('Output parity failed')
            worst_gradient=0.
            for offset in range(0,len(data),plan['batchPlayers']):
                group=data[offset:offset+plan['batchPlayers']];targets=[];adv=[]
                for e in group:
                    reward=np.zeros(len(e.selected));reward[-1]=e.reward
                    done=np.zeros(len(reward),dtype=np.bool_);done[-1]=True
                    x,y=advantages(reward,e.values,done,0.,gamma=1.,lam=plan['update']['lambda'])
                    adv.extend(x);targets.extend(y)
                for model in (a,b):
                    model.zero_grad(set_to_none=True);logits,values,chosen=replay(model,group,'cuda')
                    old=torch.as_tensor(np.concatenate([e.logprob for e in group]),device='cuda')
                    loss,_=ppo_loss(logits,chosen,values,old,torch.as_tensor(np.asarray(adv),device='cuda'),
                        torch.as_tensor(np.asarray(targets),device='cuda'),clip=plan['update']['clip'],
                        entropy_weight=plan['update']['entropyWeight']);loss.backward()
                error=0.;norm=0.
                for (na,pa),(nb,pb) in zip(a.named_parameters(),b.named_parameters()):
                    if na!=nb or (pa.grad is None)!=(pb.grad is None):raise ValueError('Gradient parameter mismatch')
                    if pa.grad is None:continue
                    if not torch.isfinite(pa.grad).all() or not torch.isfinite(pb.grad).all():raise ValueError('Nonfinite gradient')
                    error+=float((pa.grad.double()-pb.grad.double()).square().sum())
                    norm+=float(pa.grad.double().square().sum())
                worst_gradient=max(worst_gradient,(error/max(norm,1e-30))**.5)
            row['maxGradientRelativeL2Error']=worst_gradient
            if worst_gradient>plan['gates']['maxGradientRelativeL2Error']:raise ValueError('Gradient parity failed')
            del a,b,model,logits,values,chosen,loss,pa,pb;torch.cuda.empty_cache();row['timings']=[]
            for repetition,order in enumerate(plan['orders']):
                endpoints={};times={};updates={}
                for variant in order:
                    checkpoint(f"{case['name']} repetition{repetition} {variant}")
                    model=model_for(case['checkpoint'],variant)
                    optimizer=torch.optim.Adam(model.parameters(),lr=plan['update']['learningRate'])
                    # Equal warmup without parameter updates; retained model starts
                    # from exactly the registered behavior weights afterward.
                    logits,values,selected=replay(model,data[:plan['batchPlayers']],'cuda')
                    (values.square().mean()+logits[torch.isfinite(logits)].square().mean()).backward()
                    model.zero_grad(set_to_none=True)
                    del logits,values,selected
                    torch.cuda.synchronize();begin=time.perf_counter()
                    metrics=update(model,optimizer,data,expected,np.random.default_rng(plan['optimizerSeed']),
                        'cuda',epochs=plan['update']['epochs'],batch_players=plan['batchPlayers'],
                        lam=plan['update']['lambda'],clip=plan['update']['clip'],
                        entropy_weight=plan['update']['entropyWeight'],max_kl=plan['update']['maxKl'])
                    torch.cuda.synchronize();elapsed=time.perf_counter()-begin
                    save(out/f"{case['name']}-{repetition}-{variant}.json",metrics)
                    times[variant]=elapsed;updates[variant]=metrics;endpoints[variant]=model
                    del optimizer
                left,right=updates['baseline'],updates['batched']
                if left['optimizerSteps']!=right['optimizerSteps'] or left['klStopped']!=right['klStopped']:
                    raise ValueError('Comparison performed different optimizer work')
                signature=lambda result:[(r['epoch'],r['players'],r['decisions'],r['applied'])
                                         for r in result['minibatches']]
                if signature(left)!=signature(right):raise ValueError('Different minibatch schedule')
                parity=compare_predictions(endpoints['baseline'],endpoints['batched'],data)
                if max(parity.values())>plan['gates']['maxPostUpdateLogprobError']:raise ValueError('Updated policies disagree')
                result={'order':order,'seconds':times,'speedup':times['baseline']/times['batched'],
                    'optimizerSteps':left['optimizerSteps'],'postUpdateParity':parity}
                row['timings'].append(result);save(out/'partial-results.json',progress)
                del endpoints,model;torch.cuda.empty_cache()
                if time.monotonic()-started>plan['wallSeconds']:raise TimeoutError('Registered wall limit')
        verify()
        if time.monotonic()-started>plan['wallSeconds']:raise TimeoutError('Registered wall limit')
        speed_pass=all(t['speedup']>=plan['gates']['minimumSpeedupEachOrder']
                       for c in progress['cases'] for t in c['timings'])
        save(out/'gate.json',{'passed':speed_pass,'integrityPassed':True,'throughputGatePassed':speed_pass,
            'cases':progress['cases'],'elapsedSeconds':time.monotonic()-started,
            'peakGpuAllocatorBytes':torch.cuda.max_memory_allocated(),
            'strengthEvidence':False,'livePilotChanged':False,'trainedCheckpointSelected':False})
        checkpoint('completed diagnostic; no automatic training launch')
    except BaseException as error:
        progress['error']=repr(error);checkpoint('failed; preserve evidence and stop')
        save(out/'gate.json',{'passed':False,'error':repr(error),'strengthEvidence':False});raise


if __name__=='__main__':main()
