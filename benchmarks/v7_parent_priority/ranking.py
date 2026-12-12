"""Learn a relative expansion priority and evaluate it inside real native quartets."""
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
from study import ROOT, HERE, compute_slot, engine, predict, wire
from review import concordance

def fit(prior,seed):
    rng=np.random.default_rng(seed)
    diffs=[]
    for i in range(40):
        a=np.loadtxt(prior/'train'/str(i)/'output.txt',ndmin=2)
        pos,neg=(a[a[:,-1]==label,:-1] for label in (1,0))
        if len(pos) and len(neg):
            diffs.append(pos[rng.integers(len(pos),size=512)]-neg[rng.integers(len(neg),size=512)])
    d=np.vstack(diffs)
    scale=np.maximum(np.sqrt(np.mean(d*d,axis=0)),1e-6)
    d=d/scale
    w=np.zeros(d.shape[1]); m=np.zeros_like(w); v=np.zeros_like(w)
    for t in range(1,201):
        grad=-(d.T@(1/(1+np.exp(np.clip(d@w,-50,50)))))/len(d)+.03*w
        m=.9*m+.1*grad; v=.999*v+.001*grad*grad
        w-=.03*(m/(1-.9**t))/(np.sqrt(v/(1-.999**t))+1e-8)
    return dict(weights=(w/scale).tolist(),informativeTrainingOrigins=len(diffs),pairs=len(d))

def evaluate(a,w,tree):
    x=a[:,:-1]
    labels=a[:,-1].reshape(-1,4)
    model=(x@w).reshape(-1,4)
    old=np.array([predict(tree,row) for row in x]).reshape(-1,4)
    sm=np.exp(model-model.max(1,keepdims=True))
    result=dict(parents=len(x),mixedQuartets=int(np.count_nonzero(labels.max(1)!=labels.min(1))),
                uniform=float(labels.mean()),oracle=float(labels.max(1).mean()))
    for name,weights,scores in [('pairwise',sm,model),('tree',old,old)]:
        probability=.25/4+.75*weights/weights.sum(axis=1,keepdims=True)
        result[name]=float(np.mean(np.sum(labels*probability,axis=1)))
        result[name+'Auc']=concordance(scores.ravel(),labels.ravel().astype(int))
    return result

def summary(rows,seed):
    rng=np.random.default_rng(seed)
    output={name:float(np.mean([r[name] for r in rows])) for name in ('uniform','oracle','pairwise','tree')}
    auc=[r for r in rows if r['pairwiseAuc'] is not None]
    output.update(origins=len(rows),informative=len(auc),parents=sum(r['parents'] for r in rows),
                  mixedQuartets=sum(r['mixedQuartets'] for r in rows))
    for model in ('pairwise','tree'):
        output[model+'Auc']=float(np.mean([r[model+'Auc'] for r in auc])) if auc else None
    for baseline in ('uniform','tree'):
        diff=np.array([r['pairwise']-r[baseline] for r in rows])
        boot=rng.choice(diff,(10000,len(diff))).mean(1)
        output['vs'+baseline]=dict(mean=float(diff.mean()),ci95=np.quantile(boot,[.025,.975]).tolist())
    return output

def run(p):
    for n,h in (p['hashes']|p['remoteHashes']).items():
        if engine.digest(ROOT/n)!=h: raise RuntimeError('Changed input '+n)
    prior=ROOT/p['prior']
    data=json.loads((prior/'protocol.json').read_bytes())
    used={tuple(c['opening']) for rows in data['cohorts'].values() for c in rows}
    for rows in p['panels'].values():
        for c in rows:
            opening=tuple(c['opening'])
            assert opening not in used
            used.add(opening)
    out=ROOT/p['output'];out.mkdir(exist_ok=False);engine.save(out/'protocol.json',p)
    locked=fit(prior,p['seed']);engine.save(out/'locked.json',locked)
    w=np.asarray(locked['weights'])
    tree=[(int(f),int(c),int(l),int(r),float(v)) for f,c,l,r,v in (s.split() for s in (prior/'model.txt').read_text().splitlines())]
    driver=out/'driver.cpp'; exe=out/'driver'
    driver.write_text('#include "'+str(ROOT/p['native'])+'"\n#define main priorDriverMain\n#include "'+str(HERE/'probe.cpp')+'"\n#undef main\n#include "'+str(HERE/'rank_probe.cpp')+'"\n')
    subprocess.run(['c++','-O3','-std=c++17',driver,'-o',exe],check=True)
    mem=next(int(l.split()[1])/1024**2 for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:'))
    cap=min(16,int((mem-48)//6))
    if cap<1:raise RuntimeError('Insufficient memory for one history')
    lanes=engine.lanes(cap);available=queue.Queue()
    for cpu in lanes:available.put(cpu)
    engine.save(out/'runtime.json',dict(cpus=lanes,memoryAvailableGiB=mem,exe=engine.digest(exe),model=engine.digest(out/'locked.json')))
    cases=[(panel,i,c) for panel,rows in p['panels'].items() for i,c in enumerate(rows)]
    def collect(item):
        panel,i,c=item;cpu=available.get()
        try:
            folder=out/panel/str(i);folder.mkdir(parents=True)
            proc=subprocess.run(['taskset','-c',str(cpu),'prlimit','--as=6442450944','--',str(exe),c['side'],str(c['seed']),str(p['seed']+i)],
                input=wire(c,True),capture_output=True,text=True,timeout=600)
            (folder/'output.txt').write_text(proc.stdout);(folder/'stderr.txt').write_text(proc.stderr)
            if proc.returncode:raise RuntimeError(str(c['folder'])+' '+proc.stderr[-500:])
            a=np.loadtxt(folder/'output.txt',dtype=int,ndmin=2)
            assert a.shape[1]==18 and 4<=len(a)<=1024 and len(a)%4==0
            metrics=evaluate(a,w,tree)
            engine.save(folder/'audit.json',dict(panel=panel,case=c,metrics=metrics))
            return panel,metrics
        finally:available.put(cpu)
    with ThreadPoolExecutor(max_workers=len(lanes)) as pool: evaluated=list(pool.map(collect,cases))
    groups={k:summary([r for panel,r in evaluated if panel==k],p['seed']) for k in p['panels']}
    allrows=summary([r for panel,r in evaluated],p['seed'])
    gates=dict(mixed=allrows['informative']>=10,
        ranking=all(g['pairwiseAuc'] is not None and g['pairwiseAuc']>.5 for g in groups.values()),
        meaningful=allrows['vsuniform']['mean']>=.01,positive=allrows['vsuniform']['ci95'][0]>0,
        betterThanTree=allrows['vstree']['mean']>0,transfer=groups['otherFamilies']['vsuniform']['mean']>0)
    result=dict(pooled=allrows,panels=groups,gates=gates,passed=all(gates.values()))
    engine.save(out/'result.json',result);print(json.dumps(result),flush=True)

if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(p['id']):run(p)
