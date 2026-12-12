"""Fit and grade the shipped 14-feature fog leaf evaluator on authentic match histories."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from memory_groups import inventory


def collect(probe, engine, historical, a3_v10, a3_field):
    splits, metadata=inventory(historical,amended=True)
    labels={}; lines=[]
    for source in (historical,a3_v10,a3_field):
        with tarfile.open(source) as tar:
            for m in tar:
                if not m.isfile() or not m.name.endswith('.json.gz'): continue
                if source==historical:
                    partition=splits[m.name]
                    if partition=='unused': continue
                    group,stem=Path(m.name).parts
                else:
                    partition='A3'
                    group='A3-'+(Path(m.name).parts[0].split('-')[-1] if source==a3_field else 'v10')
                    stem=Path(m.name).name
                _,seed,color=stem.split('.')[0].split('-')
                game=json.loads(gzip.decompress(tar.extractfile(m).read()))
                key=f'{group}/{seed}/{color}'
                if key in labels: raise ValueError(key)
                labels[key]=partition,group.split('-')[-1],group+'/'+seed,{'1-0':1.,'0-1':0.,'1/2-1/2':.5}[game['result']]
                lines.append('GAME '+key)
                for before,after in zip(game['frames'],game['frames'][1:]):
                    lines.append(' '.join((after['move'], before['white'],before['black'])))
    proc=subprocess.run([probe,engine],text=True,input='\n'.join(lines)+'\n',capture_output=True)
    if proc.returncode: raise RuntimeError(proc.stderr[-1600:])
    ids=[]; plies=[]; stock=[]; xs=[]
    for line in proc.stdout.splitlines():
        ident,ply,sf,*features=line.split()
        if len(features)!=14: raise ValueError(line)
        ids.append(ident);plies.append(int(ply));stock.append(float(sf));xs.append(list(map(float,features)))
    return metadata,labels,np.array(ids),np.array(plies),np.array(stock),np.array(xs)


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-50.,50.)))


def fit(x,y,weights):
    prior=np.zeros(x.shape[1]);prior[0]=1.
    w=prior.copy()
    for _ in range(60):
        p=sigmoid(x@w)
        gradient=x.T@(weights*(p-y))+(w-prior)
        hessian=x.T@((weights*p*(1-p))[:,None]*x)+np.eye(len(w))
        step=np.linalg.solve(hessian,gradient)
        w-=step
        if max(abs(step))<1e-9: return w
    raise RuntimeError('Fit did not converge')


def main(probe,engine,historical,a3_v10,a3_field):
    groups,labels,ids,plies,stock,x=collect(probe,engine,historical,a3_v10,a3_field)
    split,opp,pair,y=map(np.array,zip(*(labels[k] for k in ids)))
    counts=Counter(ids); weights=np.array([1/counts[k] for k in ids])
    train=split=='train'
    for group,minimum in [('train',200),('validation',50)]:
        if len(set(ids[split==group]))<minimum:raise ValueError(group)
    y=y.astype(float)
    k=fit(x[train,:9],y[train],weights[train]); f=fit(x[train],y[train],weights[train])
    raw=(stock+1)/2
    conventional=sigmoid(x[:,:9]@k);fog=sigmoid(x@f)
    allp=np.clip(np.stack([raw,conventional,fog,.75*raw+.25*fog],axis=1),1e-6,1-1e-6)
    losses=-y[:,None]*np.log(allp)-(1-y[:,None])*np.log1p(-allp)
    brier=(allp-y[:,None])**2
    rc7=np.char.startswith(split,'test-')
    ranges={'validation':split=='validation','novel':split=='test-novel-opening'}
    for family,mask in [('RC7',rc7),('A3',split=='A3')]:
        for v in ('v10','v9','v8'): ranges[family+'-'+v]=mask&(opp==v)
    def assess(mask):
        games=Counter(ids[mask])
        w=np.array([1/games[g] for g in ids[mask]])
        pairs=np.unique(pair[mask]); units=pair[mask]
        nums=np.array([w[units==u].sum() for u in pairs])
        delta=(losses[mask,2]-losses[mask,1])*w
        sums=np.array([delta[units==u].sum() for u in pairs])
        rng=np.random.default_rng(62715); drawn=rng.integers(len(pairs),size=(10000,len(pairs)))
        interval=np.quantile(sums[drawn].sum(axis=1)/nums[drawn].sum(axis=1),[.025,.975]).tolist()
        return dict(games=len(games),pairs=len(pairs),positions=int(mask.sum()),logLoss=np.average(losses[mask],axis=0,weights=w).tolist(),
            brier=np.average(brier[mask],axis=0,weights=w).tolist(),fogMinusConventional95=interval)
    reports={key:assess(mask) for key,mask in ranges.items()}
    passed=reports['novel']['fogMinusConventional95'][1]<0
    for q in reports.values():
        raw_loss,base,full,blend=q['logLoss']
        passed &= full<base and blend<raw_loss
    byphase={str(hi):assess(rc7&(plies>=hi-1)&(plies<=hi)) for hi in (31,59,87)}
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    print(json.dumps(dict(gate=bool(passed),groups=groups,rawGames=len(labels),eligibleGames=len(counts),trainingGames=len(set(ids[train])),
        columns=['stock','conventional','fog','deployedBlend'],weights={'conventional':k.tolist(),'fog':f.tolist()},
        scores=reports,rc7ByPhase=byphase,digests={p.name:sha(p) for p in (probe,engine,historical,a3_v10,a3_field,Path(__file__),Path(__file__).with_name('protocol.json'))}),indent=2))

if __name__=='__main__': main(*map(Path,sys.argv[1:]))
