"""Train and qualify a private parent scheduler on archived native midgames."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from time import monotonic
import gzip
import json
import os
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.compute_slot import compute_slot


def training_tree(x,y):
    tree=[]
    def grow(ids,depth):
        targets=y[ids];n=len(ids);pos=targets.sum()
        node=[-1,0,0,0,(pos+1)/(n+2)]
        index=len(tree);tree.append(node)
        if depth==5 or n<384 or pos in (0,n):return index
        best=0.;decision=None
        for j in range(x.shape[1]):
            col=x[ids,j]
            n_left=np.bincount(col).cumsum()[:-1]
            if not len(n_left):continue
            p_left=np.bincount(col,weights=targets).cumsum()[:-1]
            valid=(n_left>=192)&(n-n_left>=192)
            if not valid.any():continue
            cuts=np.flatnonzero(valid)
            gains=(p_left[cuts]**2/n_left[cuts]+(pos-p_left[cuts])**2/(n-n_left[cuts])-pos**2/n)
            top=np.argmax(gains)
            if gains[top]>best+1e-9:
                best=gains[top];decision=(j,int(cuts[top]))
        if decision is not None:
            j,cut=decision;left=x[ids,j]<=cut
            node[:4]=[j,cut,grow(ids[left],depth+1),grow(ids[~left],depth+1)]
        return index
    grow(np.arange(len(y)),0)
    return tree


def predict(tree,x):
    node=0
    while tree[node][0]>=0:
        j,cut,left,right,_=tree[node]
        node=left if x[j]<=cut else right
    return tree[node][4]


def wire(c,training):
    folder=ROOT/c['folder']
    for file, expected in ((folder/'spec.json',c['specSha']),(folder/'replay.json.gz',c['replaySha']),(folder/(c['side']+'.jsonl.gz'),c['traceSha'])):
        assert engine.digest(file)==expected,str(file)
    with gzip.open(folder/'replay.json.gz','rt') as f:frames=json.load(f)['frames']
    own=c['side'];ply=2*(c['turn']-1)+int(own=='black')
    assert len(frames)>ply+2
    prefix=engine.transcript(c).splitlines()
    assert prefix[-1]==frames[ply][own]
    parts=prefix[:-1]+['TARGET',prefix[-1],frames[ply+1]['move'],frames[ply+1][own],frames[ply+2][own]]
    if not training:parts.extend([frames[j]['board'] for j in (ply,ply+2)])
    return '\n'.join(parts)+'\n'


KEYS=('parents','expanded','generated','seconds','active','placement','king','threat','rescue','nextAlive','nextActive','nextSeconds','nextPlacement','nextKing','nextThreat','selectionSeconds')


def report(rows,validation,plan):
    modes=('full','uniform','evidence','model')
    def summarize(rs):
        out={}
        for mode in modes:
            a=[r['arms'][mode] for r in rs]
            out[mode]={k:sum(v[k] for v in a) for k in ('seconds','nextSeconds','generated','parents','expanded','rescue','nextAlive','placement','king','threat','nextPlacement','nextKing','nextThreat','selectionSeconds')}
        rng=np.random.default_rng(plan['seed'])
        for base in ('full','uniform','evidence'):
            delta=np.array([r['arms']['model']['nextPlacement']-r['arms'][base]['nextPlacement'] for r in rs])
            draws=rng.choice(delta,(10000,len(rs))).mean(1)
            out['vs'+base]=dict(delta=float(delta.mean()),ci95=np.percentile(draws,[2.5,97.5]).tolist(),gained=int(sum(delta==1)),lost=int(sum(delta==-1)))
        return out
    parts={k:summarize([r for r in rows if r['panel']==k]) for k in ('native','otherFamilies')}
    allrows=summarize(rows);model,full,uniform=(allrows[m] for m in ('model','full','uniform'))
    gates=dict(brier=validation['brier']<validation['constantBrier'],speed=model['seconds']<=.65*full['seconds'],
        noAdditionalEmpty=all(r['arms']['model']['nextAlive']>=r['arms']['full']['nextAlive'] for r in rows),
        nearFull=allrows['vsfull']['delta']>=-.05,weightedGain=allrows['vsuniform']['ci95'][0]>0,
        transfer=parts['otherFamilies']['vsuniform']['delta']>0,tactical=model['threat']>=uniform['threat'])
    return dict(origins=len(rows),pooled=allrows,panels=parts,validation=validation,gates=gates,passed=all(gates.values()))


def run(p):
    for n,h in (p['hashes']|p['remoteHashes']).items():assert engine.digest(ROOT/n)==h,n
    out=ROOT/p['output'];out.mkdir(exist_ok=False);engine.save(out/'protocol.json',p)
    src=out/'driver.cpp';src.write_text('#include "'+str(ROOT/p['native'])+'"\n'+(HERE/'probe.cpp').read_text())
    exe=out/'driver';subprocess.run(['c++','-O3','-std=c++17',src,'-o',exe],check=True)
    mem=next(int(l.split()[1])/1024**2 for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:'))
    limit=int((mem-48)//6)
    if limit<1:raise RuntimeError('Insufficient memory for one case')
    lanes=engine.lanes(min(limit,16));engine.save(out/'runtime.json',dict(cpus=lanes,memoryAvailableGiB=mem,driver=engine.digest(exe)))
    model_path=out/'model.txt'
    def collect(label,cases,train):
        import queue
        available=queue.Queue()
        for cpu in lanes:available.put(cpu)
        def one(index_case):
            idx,c=index_case; cpu=available.get()
            try:
                folder=out/label/str(idx);folder.mkdir(parents=True)
                args=['taskset','-c',str(cpu),'prlimit','--as=6442450944','--',str(exe),'train' if train else 'test',c['side'],str(c['seed']),str(p['seed']+idx),str(model_path)]
                proc=subprocess.run(args,input=wire(c,train),capture_output=True,text=True,timeout=600)
                (folder/'stderr.txt').write_text(proc.stderr);(folder/'output.txt').write_text(proc.stdout)
                if proc.returncode:raise RuntimeError(str(c['folder'])+' '+proc.stderr[-500:])
                if train:
                    a=np.loadtxt(folder/'output.txt',dtype=int,ndmin=2)
                    assert a.shape[1]==18 and 0<len(a)<=1024,a.shape
                    # Equal total weight per opening even when a sighting sharply narrows its input.
                    a=a[np.arange(1024)*len(a)//1024]
                    return a
                arms={}
                for line in proc.stdout.splitlines():
                    mode,*nums=line.split()
                    arms[mode]={k:float(v) if k in ('seconds','nextSeconds','selectionSeconds') else int(v) for k,v in zip(KEYS,nums,strict=True)}
                assert set(arms)=={'full','uniform','evidence','model'}
                full=arms['full']
                assert full['active']==c['expected'] and full['nextActive']==c['expectedNext'],(full,c)
                assert all(arms[m]['expanded']==(full['parents']+3)//4 for m in ('uniform','model','evidence'))
                result=dict(panel=label,case=c,arms=arms);engine.save(folder/'audit.json',result)
                return result
            finally:available.put(cpu)
        with ThreadPoolExecutor(max_workers=len(lanes)) as pool:return list(pool.map(one,enumerate(cases)))
    data=p['cohorts'];train=np.concatenate(collect('train',data['train'],True))
    tree=training_tree(train[:,:-1],train[:,-1]);model_path.write_text(''.join(' '.join(map(str,n))+'\n' for n in tree))
    engine.save(out/'locked.json',dict(model=engine.digest(model_path),nodes=len(tree),trainRows=len(train),positive=train[:,-1].mean()))
    val=np.concatenate(collect('validation',data['validation'],True))
    preds=np.asarray([predict(tree,r[:-1]) for r in val]);y=val[:,-1]
    validation=dict(rows=len(val),brier=float(np.mean((preds-y)**2)),constantBrier=float(np.mean((train[:,-1].mean()-y)**2)))
    print('locked',len(tree),'nodes',validation,flush=True)
    rows=[]
    for label in ('native','otherFamilies'):
        rows.extend(collect(label,data[label],False))
        print('finished',label,flush=True)
    summary=report(rows,validation,p);engine.save(out/'result.json',summary);print('gates',summary['gates'],flush=True)

if __name__=='__main__':
    plan=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(plan['id']):run(plan)
