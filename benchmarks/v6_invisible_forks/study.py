"""Run both CPU-budgeted data arms, paired GPU fits and native 32-root evaluation."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np
from benchmarks.v6_invisible_forks.panel import inspect,grade,summarize
from benchmarks.v6_invisible_forks.simulate import generate,EYE
from benchmarks.v6_simulated_belief.data import extract
from benchmarks.v6_simulated_belief.study import save,sha


def array_rows(rows):
    return np.stack([x for x,y in rows]),np.stack([y for x,y in rows]).astype(np.float16)


def shard(task):
    common,arms,stats=generate(task)
    return array_rows(common),{k:array_rows(v) for k,v in arms.items()},stats


def fit(plan,out,shared,augment,locks):
    import torch
    from benchmarks.v6_simulated_belief.model import Belief
    assert torch.cuda.is_available()
    torch.set_num_threads(1)
    def to_gpu(arr):
        return tuple(torch.from_numpy(a).to('cuda') for a in arr)
    base_x,base_y=to_gpu(shared)
    trained= {'parent':[], 'ordinary':[], 'fork':[]}
    evidence=[]
    for lock in locks:
        initial=Path(plan['baseline']).parent/lock['weights']
        seed=lock['seed']
        def initialized():
            model=Belief().cuda()
            model.load_state_dict(torch.load(initial,map_location='cuda',weights_only=True))
            return model
        trained['parent'].append(initialized().eval())
        for arm in (('ordinary','fork') if seed%2 else ('fork','ordinary')):
            aug_x,aug_y=to_gpu(augment[arm])
            torch.manual_seed(seed)
            rng=np.random.default_rng(seed)
            aug_rng=np.random.default_rng(seed+1)
            model=initialized()
            optimizer=torch.optim.AdamW(model.parameters(),lr=plan['lr'],weight_decay=.008)
            torch.cuda.synchronize()
            start=time.monotonic()
            model.train()
            shared_indices=hashlib.sha256()
            for step in range(plan['fitSteps']):
                idx=rng.integers(len(base_x),size=plan['batch']//2)
                shared_indices.update(idx.tobytes())
                idx=torch.as_tensor(idx,device='cuda')
                ai=torch.as_tensor(aug_rng.integers(len(aug_x),size=plan['batch']//2),device='cuda')
                x=torch.cat([base_x[idx],aug_x[ai]])
                y=torch.cat([base_y[idx],aug_y[ai]]).float()
                hidden=x[:,0]==13
                logp=model(x).clamp_min(1e-9).log()
                ce=-(logp*y).sum(-1)
                royal=hidden*y[:,:,6]
                loss=ce[hidden].mean()-.1*(royal*logp[:,:,6]).sum()/royal.sum().clamp_min(1)
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),2.)
                optimizer.step()
            torch.cuda.synchronize()
            elapsed=time.monotonic()-start
            assert torch.isfinite(loss)
            dest=out/f'{arm}-{seed}.pt'
            torch.save(model.state_dict(),dest)
            evidence.append(dict(arm=arm,seed=seed,weights=dest.name,sha256=sha(dest),steps=plan['fitSteps'],
                examples=plan['fitSteps']*plan['batch'],sharedIndices=shared_indices.hexdigest(),
                gpuWallSeconds=elapsed,device=torch.cuda.get_device_name()))
            trained[arm].append(model.eval())
            print('Locked',arm,seed,'seconds',round(elapsed,1),flush=True)
    for lock in locks:
        assert len({s['sharedIndices'] for s in evidence if s['seed']==lock['seed']})==1
    save(out/'locked.json',evidence)
    return trained


def evaluate(rows,models,plan):
    import torch
    x=torch.from_numpy(np.stack([r['x'] for r in rows])).cuda()
    with torch.inference_mode():
        probs={arm:torch.cat([sum(m(xx) for m in pair)/len(pair) for xx in x.split(128)]).cpu().numpy()
               for arm,pair in models.items()}
    return [grade(r,{'uniform':None,**{a:p[i] for a,p in probs.items()}},plan['rootDraws']) for i,r in enumerate(rows)]


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--plan',required=True); args=ap.parse_args()
    plan=json.loads(Path(args.plan).read_text())
    assert os.environ.get('FOW_GPU_PILOT')=='1'
    for p,h in plan['hashes'].items():
        if sha(p)!=h:raise ValueError('Study input changed '+p)
    parent=json.loads(Path(plan['parentPlan']).read_text())
    train=[g for g in json.loads(Path(parent['manifest']).read_text())['games'] if g['split']=='train']
    roster=json.loads(Path(plan['roster']).read_text())
    assert not {g['family'] for g in roster}&{g['family'] for g in train}
    out=Path(plan['output']);out.mkdir(exist_ok=False)
    save(out/'protocol.json',plan)
    locks=json.loads(Path(plan['baseline']).read_text())
    openings=[]
    for g in train:
        raw=Path(g['path']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==g['sha256']
        fs=json.loads(gzip.decompress(raw))['frames']
        if len(fs)>9:openings.append([f['move'] for f in fs[1:9]])
    with tempfile.TemporaryDirectory() as tmp, ProcessPoolExecutor(max_workers=plan['shards']) as workers:
        binary=str(Path(tmp)/'pool')
        subprocess.run(['c++','-O3','-std=c++17','-I',plan['source'],'benchmarks/v6_invisible_forks/pool.cpp','-o',binary],check=True)
        generation=[workers.submit(shard,(i,plan,openings)) for i in range(plan['shards'])]
        # Pool processes were started before initializing any CUDA runtime.
        archives=list(workers.map(extract,[(g,parent) for g in train],chunksize=12))
        shared=array_rows([(r['x'],EYE[r['y']]) for group in archives for r in group])
        del archives
        gen=[f.result() for f in generation]
        totals={arm:sum(g[2][arm]['cpu'] for g in gen) for arm in ('ordinary','fork')}
        work=dict(shards=[g[2] for g in gen],cpuSeconds=totals,archiveRows=len(shared[0]),
            commonRows=sum(len(g[0][0]) for g in gen),
            ordinaryRows=sum(len(g[1]['ordinary'][0]) for g in gen),forkRows=sum(len(g[1]['fork'][0]) for g in gen))
        print('Augmentation', {k:v for k,v in work.items() if k!='shards'},flush=True)
        save(out/'compute.json',work)
        assert max(totals.values())/min(totals.values())<1.02
        shared=tuple(np.concatenate([shared[i]]+[g[0][i] for g in gen]) for i in range(2))
        augment={a:tuple(np.concatenate([g[1][a][i] for g in gen]) for i in range(2)) for a in ('ordinary','fork')}
        del gen,generation
        # Up to four native enumerations concurrently bound peak memory.
        targets=iter(roster)
        pending={workers.submit(inspect,(g,plan,binary)) for g in [next(targets) for _ in range(4)]}
        models=fit(plan,out,shared,augment,locks)
        del shared,augment
        results=[]; closed=0
        while pending:
            done=next(as_completed(pending))
            pending.remove(done)
            examples=done.result()
            g=next(targets,None)
            if g:pending.add(workers.submit(inspect,(g,plan,binary)))
            if examples:results.extend(evaluate(examples,models,plan))
            closed+=1
            if closed%12==0:print('Graded games',closed,'positions',len(results),flush=True)
    results.sort(key=lambda r:(r['game'],r['ply']))
    save(out/'positions.json',results)
    summary=summarize(results)
    gate=all(summary['silent'][m].get('families',0)>=20 and summary['silent'][m]['interval'][0]>0 for m in ('king','threat'))
    save(out/'result.json',dict(games=len(roster),positions=len(results),positiveGate=gate,
        emptyPools=sum(r['pool']==0 for r in results),widePools=sum(r['pool']>32 for r in results),metrics=summary,
        rosterHash=sha(plan['roster']),fitHash=sha(out/'locked.json'),positionsHash=sha(out/'positions.json')))
    print('PASS' if gate else 'NO ADVANCEMENT',flush=True)


if __name__=='__main__':
    main()
