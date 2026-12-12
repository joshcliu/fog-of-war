"""Grade the frozen private-reply probabilities by seed pair and opponent."""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

import numpy as np


def collect(program, table, sources):
    text=[]; outcomes={}; ids=set()
    for archive in sources:
        with tarfile.open(archive) as t:
            for f in t:
                if not f.isfile() or not f.name.endswith('.json.gz'): continue
                parts=Path(f.name).parts
                opponent=parts[0].split('-')[-1] if len(parts)>1 else 'v10'
                _,pair,color=Path(f.name).name.split('.')[0].split('-')
                game_id=f'{opponent}/{pair}/{color}'
                if game_id in ids: raise ValueError(game_id)
                ids.add(game_id)
                game=json.loads(gzip.decompress(t.extractfile(f).read()))
                frames=game['frames']
                text.append(f'GAME {game_id} {int(color=="black")}')
                outcomes[game_id]=(len(frames)-2,game['reason'])
                for i,(before,after) in enumerate(zip(frames,frames[1:])):
                    text.append(after['move']+' '+before['white' if i%2==0 else 'black'])
    run=subprocess.run([program,table],input='\n'.join(text)+'\n',text=True,capture_output=True)
    if run.returncode: raise RuntimeError(run.stderr)
    out=[]
    for line in run.stdout.splitlines():
        game,ply,group,legal,bad,model,miss=line.split()
        if int(miss) and outcomes[game]!=(int(ply),'King capturable'):
            raise ValueError(f'Flagged loss differs from referee outcome: {line} {outcomes[game]}')
        other,pair,color=game.split('/')
        out.append((other,int(pair),color,int(group),int(bad)/int(legal),float(model),int(miss)))
    return out,collections.Counter(k.split('/')[0] for k in ids)


def logodds(p):
    p=np.clip(p,1e-9,1-1e-9)
    return np.clip(np.log(p/(1-p)),-8.,8.)


def fit(x,y):
    mu=x.mean(axis=0); sd=np.maximum(x.std(axis=0),1e-6)
    def design(xs): return np.column_stack([np.ones(len(xs)),(xs-mu)/sd])
    X=design(x);w=np.zeros(X.shape[1]); reg=np.eye(X.shape[1]); reg[0,0]=0.
    def sigmoid(z): return 1/(1+np.exp(-np.clip(z,-50,50)))
    for _ in range(60):
        p=sigmoid(X@w)
        grad=X.T@(p-y)+reg@w
        h=X.T@((p*(1-p))[:,None]*X)+reg
        step=np.linalg.solve(h,grad);w-=step
        if np.max(np.abs(step))<1e-8:break
    return lambda xs:sigmoid(design(xs)@w),dict(weights=w.tolist(),mean=mu.tolist(),scale=sd.tolist())


def evaluate(rows):
    others=np.array([r[0] for r in rows]); pairs=np.array([r[1] for r in rows])
    strata=np.array([r[3] for r in rows]);x=logodds(np.array([r[4:6] for r in rows]));y=np.array([r[6] for r in rows])
    dev=(others=='v10')&(pairs<60)
    p=np.zeros((len(y),2));params={}
    for group in (0,1):
        matches=strata==group
        params[group]=[]
        for idx in (0,1):
            d=x[:,:idx+1]
            pred,model=fit(d[dev&matches],y[dev&matches])
            p[matches,idx]=pred(d[matches]);params[group].append(model)
    p=np.clip(p,1e-9,1-1e-9)
    loss=-y[:,None]*np.log(p)-(1-y)[:,None]*np.log1p(-p)
    brier=(y[:,None]-p)**2
    reports={};rng=np.random.default_rng(47145)
    for other in sorted(set(others)):
        m=(others==other)&~dev
        diff=(loss[:,1]-loss[:,0])
        ids=np.unique(pairs[m])
        sums=np.array([diff[m&(pairs==i)].sum() for i in ids])
        nums=np.array([np.sum(m&(pairs==i)) for i in ids])
        res=rng.integers(len(ids),size=(10000,len(ids)))
        ci=np.quantile(sums[res].sum(axis=1)/nums[res].sum(axis=1),[.025,.975]).tolist()
        reports[other]=dict(decisions=int(m.sum()),events=int(y[m].sum()),pairs=len(ids),
           logLoss=loss[m].mean(axis=0).tolist(),brier=brier[m].mean(axis=0).tolist(),
           predictedEvents=p[m].sum(axis=0).tolist(),deltaLogLoss95=ci,
           byStratum={g:dict(decisions=int((m&(strata==g)).sum()),events=int(y[m&(strata==g)].sum()),
               predicted=p[m&(strata==g)].sum(axis=0).tolist()) for g in (0,1)})
    passed=all(v['events']>=10 and v['logLoss'][1]<v['logLoss'][0] for v in reports.values()) and all(params[g][1]['weights'][-1]>0 for g in (0,1))
    return dict(parameters=params,holdout=reports,passGate=bool(passed))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('program',type=Path);ap.add_argument('table',type=Path)
    ap.add_argument('archives',nargs='+',type=Path)
    args=ap.parse_args()
    rows,games=collect(args.program,args.table,args.archives)
    if games!={'v10':200,'v9':100,'v8':100}: raise ValueError(games)
    report=evaluate(rows)
    report['games']=dict(games)
    report['inputs']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [args.table,*args.archives]}
    print(json.dumps(report,indent=2))
