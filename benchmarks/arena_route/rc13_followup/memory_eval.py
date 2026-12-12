"""Opening- and seed-grouped transfer of a one-turn defender-history hazard."""
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import numpy as np

from hazard_eval import fit, logodds
from memory_groups import inventory


def main(program, table, archive):
    splits,inventory_report=inventory(archive,amended=True)
    partitions=inventory_report['games']
    if partitions['train']<200 or partitions['validation']<50: raise ValueError(partitions)
    inputs=[]; ends={}
    with tarfile.open(archive) as tar:
        for m in tar:
            if splits.get(m.name,'unused')=='unused': continue
            candidate_color=m.name.endswith('black.json.gz')
            g=json.loads(gzip.decompress(tar.extractfile(m).read()))
            frames=g['frames']
            inputs.append(f'GAME {m.name} {int(candidate_color)}')
            ends[m.name]=(len(frames)-2,g['reason'])
            for ply,(b,a) in enumerate(zip(frames,frames[1:])):
                inputs.append(a['move']+' '+b['white' if ply%2==0 else 'black'])
    res=subprocess.run([program,table,'--history'],input='\n'.join(inputs)+'\n',capture_output=True,text=True)
    if res.returncode: raise ValueError(res.stderr)
    parts=[];groups=[];pairs=[];opponents=[];X=[];Y=[]
    for line in res.stdout.splitlines():
        n,ply,group,legal,bad,model,miss,captured,seen,exposed,men=line.split()
        if int(miss) and ends[n]!=(int(ply),'King capturable'):raise ValueError(n)
        cohort,stem=n.split('/')
        pairs.append(cohort+'-'+stem.split('-')[1]);opponents.append(cohort.split('-')[-1])
        parts.append(splits[n]);groups.append(int(group))
        X.append([logodds(int(bad)/int(legal)),logodds(float(model)),int(captured),int(seen),float(exposed),int(men)])
        Y.append(int(miss))
    parts,groups,pairs,opponents,x,y=map(np.array,(parts,groups,pairs,opponents,X,Y))
    train=parts=='train';valid=parts=='validation';test=np.char.startswith(parts,'test-')
    if y[valid].sum()<10:raise ValueError('Too few validation losses')
    p=np.zeros((len(y),2));models={}
    for g in (0,1):
        sel=groups==g
        if min(y[sel&train].sum(),(1-y[sel&train]).sum())==0:raise ValueError('No training support')
        for i,k in enumerate((1,x.shape[1])):
            fn,weights=fit(x[train&sel,:k],y[train&sel])
            p[sel,i]=fn(x[sel,:k]);models[f'{g}-{i}']=weights
    p=np.clip(p,1e-9,1-1e-9)
    loss=-y[:,None]*np.log(p)-(1-y[:,None])*np.log1p(-p)
    report={}
    cuts={'validation':valid,'novel':parts=='test-novel-opening'}
    cuts.update({o:test&(opponents==o) for o in ('v10','v9','v8')})
    rng=np.random.default_rng(97127)
    for name,mask in cuts.items():
        ids=np.unique(pairs[mask])
        num=np.array([np.sum(mask&(pairs==v)) for v in ids])
        sums=np.array([(loss[:,1]-loss[:,0])[mask&(pairs==v)].sum() for v in ids])
        drawn=rng.integers(len(ids),size=(10000,len(ids)))
        report[name]=dict(decisions=int(mask.sum()),hiddenLosses=int(y[mask].sum()),pairs=len(ids),
            logLoss=loss[mask].mean(axis=0).tolist(),brier=((p[mask]-y[mask,None])**2).mean(axis=0).tolist(),
            predicted=p[mask].sum(axis=0).tolist(),
            strata={g:dict(decisions=int((mask&(groups==g)).sum()),losses=int(y[mask&(groups==g)].sum()),
                       logLoss=loss[mask&(groups==g)].mean(axis=0).tolist()) for g in (0,1)},
            delta95=np.quantile(sums[drawn].sum(axis=1)/num[drawn].sum(axis=1),[.025,.975]).tolist())
    qualifies=all(v['logLoss'][1]<v['logLoss'][0] for v in report.values())
    qualifies &= all(report[o]['hiddenLosses']>=10 for o in ('v10','v9','v8'))
    print(json.dumps(dict(groups=inventory_report,score=report,models=models,passGate=qualifies),indent=2))

if __name__=='__main__': main(*map(Path,sys.argv[1:]))
