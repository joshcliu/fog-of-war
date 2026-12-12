"""Fit one material-by-remaining-force interaction, then report out-of-game forecasts."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.leaf_learning.conversion_fit import interval
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/local-rc1-exchange-value-2026-11-19-v1.json"
VALUE=dict(p=1,n=3,b=3,r=5,q=9,k=0)

def rows(games):
    inputs=[];targets=[];owners=[];weights=[]
    for i,g in enumerate(games):
        path=ROOT/g["path"]
        assert sha(path)==g["sha256"]
        replay=read(path)
        for example in g["examples"]:
            ply=example["ply"]
            frame=replay["frames"][ply];board=frame["board"]
            sign=1 if ply%2==0 else -1
            white=sum(VALUE[p.lower()] for p in board if p.isupper())
            black=sum(VALUE[p] for p in board if p.islower())
            lead=(white-black)*sign
            assert abs(lead/10-example["x"][-5])<1e-9
            phase=1-min(78,white+black)/78
            raw=example["x"][-1]
            sf=2*(500/600)*np.arctanh(np.clip(raw,-.999,.999))
            pts={"1-0":1.,"1/2-1/2":.5,"0-1":0.}[replay["result"]]
            assert example["y"] == (pts if sign==1 else 1-pts)
            inputs.append((1.,sf,np.clip(lead,-9,9)/5,phase));targets.append(example["y"])
            owners.append(i);weights.append(1./len(g["examples"]))
    return np.array(inputs),np.array(targets),np.array(owners),np.array(weights)


def expit(z):
    return np.exp(-np.logaddexp(0.,-z))


def fit(x,y,w):
    w=w/w.sum()
    penalty=np.diag([0.]+[.01]*(x.shape[1]-1))
    beta=np.zeros(x.shape[1])
    def loss(b):
        z=x@b
        return w@(np.logaddexp(0,z)-y*z)+.5*b@penalty@b
    for _ in range(70):
        prob=expit(x@beta)
        grad=x.T@(w*(prob-y))+penalty@beta
        if np.max(np.abs(grad))<1e-9:
            return beta
        fisher=x.T@((w*prob*(1-prob))[:,None]*x)+penalty
        step=np.linalg.solve(fisher,grad)
        scale=1.
        while loss(beta-scale*step)>loss(beta)+1e-15:
            scale*=.5
            if scale<1e-10: raise RuntimeError("no descending step")
        beta-=scale*step
    raise RuntimeError("fit failed to converge")


def design(x,center):
    return np.column_stack((x,x[:,2]*(x[:,3]-center)))


def main():
    p=read(PLAN);source=ROOT/p["data"];out=ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    collection=read(source/"collection.json");assert collection["rows"]==sha(source/"rows.jsonl")
    all_games=[json.loads(line) for line in (source/"rows.jsonl").open()]
    groups={s:[g for g in all_games if g["split"]==s and g["validated"] and g["examples"]]
            for s in ("train","validation","test","linux")}
    openings={s:{g["opening"] for g in gs} for s,gs in groups.items()}
    assert not any(openings[a]&openings[b] for a in openings for b in openings if a!=b)
    x,y,_,w=rows(groups["train"])
    center=float(np.average(x[:,3],weights=w))
    base=fit(x,y,w);full=fit(design(x,center),y,w)
    beta=float(full[-1]);delta_cp=300*beta*10/78
    params=dict(center=center,beta=beta,equalRookExchangeCp=delta_cp,base=base.tolist(),full=full.tolist(),
                games=len(groups["train"]),positions=len(x),rows=collection["rows"],fitSource=sha(Path(__file__)),
                play=abs(delta_cp)>=1)
    save(out/"model.json",params)
    panels={}
    for s in ("validation","test","linux"):
        games=groups[s];x,y,owner,w=rows(games)
        base_error=np.bincount(owner,weights=w*(expit(x@base)-y)**2)
        full_error=np.bincount(owner,weights=w*(expit(design(x,center)@full)-y)**2)
        panels[s]=dict(games=len(games),positions=len(y),base=float(base_error.mean()),interaction=float(full_error.mean()),
                       difference=interval(games,full_error-base_error,p["seed"]))
    save(out/"summary.json",dict(model=sha(out/"model.json"),panels=panels))
    print(json.dumps(dict(model=params,panels=panels)),flush=True)


if __name__=="__main__":
    main()
