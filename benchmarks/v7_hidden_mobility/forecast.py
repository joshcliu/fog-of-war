"""Predict a latent opponent-pool condition before acting, using only the mover's information."""
from collections import defaultdict
import gzip
import json
from math import log1p
from pathlib import Path
import tempfile
import numpy as np
from benchmarks.compute_slot import compute_slot

ROOT=Path(__file__).resolve().parents[2]
SIDES=("white","black")
BASE_FEATURES=5
def read(path):
    return json.loads(path.read_bytes())
def traces(path):
    with gzip.open(path,"rt") as f:return [json.loads(l) for l in f]

def features(view,prior,white,index,positions):
    enemy=str.islower if white else str.isupper
    own=str.isupper if white else str.islower
    own_squares=[i for i,c in enumerate(view) if own(c)]
    enemies=[(i,c.lower()) for i,c in enumerate(view) if enemy(c)]
    surely_seen=set()
    for src,k in enemies:
        for dst in own_squares:
            dx=dst%8-src%8; dy=dst//8-src//8
            if k=="p" and abs(dx)==1 and dy==(-1 if white else 1):surely_seen.add(dst)
            if k=="n" and sorted((abs(dx),abs(dy)))==[1,2]:surely_seen.add(dst)
            if k=="k" and max(abs(dx),abs(dy))==1:surely_seen.add(dst)
            line=(k in "qr" and (dx==0 or dy==0)) or (k in "qb" and abs(dx)==abs(dy))
            if line:
                step=int(np.sign(dx))+8*int(np.sign(dy))
                if all(view[t]=="-" for t in range(src+step,dst,step)):surely_seen.add(dst)
    base=[index/20,min(index,20)/20,min(index,40)/40,log1p(positions),int(positions==0)]
    def history(n,selector):
        xs=prior[-n:]
        return sum(selector(old,new) for old,new in xs)/max(1,len(xs))
    rich=[view.count("?"),len(enemies),sum(k=="p" for _,k in enemies),len(own_squares),len(surely_seen),
          sum(view[s].lower() in "rq" for s in surely_seen),sum(k=="k" for _,k in enemies),
          sum(view[i]=="?" for i in (27,28,35,36)), history(5,lambda a,b:a==b),
          history(5,lambda a,b:sum(x!=y for x,y in zip(a,b))),
          history(10,lambda a,b:sum(own(x) for x in a)-sum(own(x) for x in b))]
    return base+rich

def dataset(path,development):
    X=[];Y=[];groups=[]
    for f in sorted((path/"match").glob("*/spec.json")):
        s=read(f)
        if not development and (s["arm"]!="off" or s["opponent"]!="v7"):continue
        with gzip.open(f.parent/"replay.json.gz","rt") as g:frames=json.load(g)["frames"]
        seats=[traces(f.parent/(n+".jsonl.gz")) for n in SIDES]
        for seat,side in enumerate(SIDES):
            previous=[]
            for i,row in enumerate(seats[seat]):
                ply=2*i+seat
                if ply+1>=len(frames):break
                cur=frames[ply][side]
                if ply:previous.append((frames[ply-1][side],cur))
                if ply<1 or "positions" not in row:continue
                j=(ply-1)//2
                if j>=len(seats[1-seat]):continue
                opposing=seats[1-seat][j]
                if "positions" not in opposing or "approximateBelief" not in opposing:continue
                assert row["move"]==frames[ply+1]["move"] and opposing["move"]==frames[ply]["move"]
                X.append(features(cur,previous,seat==0,i+1,row["positions"]))
                Y.append(not opposing["approximateBelief"] and opposing["positions"]>=100000)
                groups.append(s["seed"])
    return np.asarray(X,float),np.asarray(Y,float),np.asarray(groups)

def fit(X,y):
    mu=X.mean(axis=0); sd=X.std(axis=0);sd[sd<1e-8]=1
    Z=np.column_stack((np.ones(len(y)),(X-mu)/sd))
    pen=np.diag([0]+[.002]*X.shape[1])
    w=np.zeros(Z.shape[1])
    for _ in range(30):
        z=Z@w
        p=1/(1+np.exp(-np.clip(z,-35,35)))
        grad=Z.T@(p-y)/len(y)+pen@w
        h=Z.T@((p*(1-p))[:,None]*Z)/len(y)+pen
        delta=np.linalg.solve(h,grad);w-=delta
        if max(abs(delta))<1e-8:break
    return dict(mu=mu.tolist(),sd=sd.tolist(),weight=w.tolist())
def predict(m,x):
    w=np.array(m["weight"])
    return 1/(1+np.exp(-np.clip(w[0]+((x-m["mu"])/m["sd"])@w[1:],-35,35)))
def run():
    out=ROOT/"results/local-v7-pressure-forecast-2026-11-22-v1";out.mkdir(exist_ok=False)
    x,y,g=dataset(ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1",True)
    models={}
    for typ,xx in (("base",x[:,:BASE_FEATURES]),("rich",x)):
        m=fit(xx,y);m["threshold"]=float(np.quantile(predict(m,xx),.90));models[typ]=m
    model_file=out/"models.json";model_file.write_text(json.dumps(models)+"\n")
    X,Y,G=dataset(ROOT/"results/sketch5-v7-behavioral-entry-field-2026-11-22-v1",False)
    assert set(g).isdisjoint(G) and len(set(G))==24
    pred={};stats={};loss={}
    for name,m in read(model_file).items():
        p=predict(m,X[:,:BASE_FEATURES] if name=="base" else X)
        selected=p>=m["threshold"]
        loss[name]=-(Y*np.log(p)+(1-Y)*np.log1p(-p))
        stats[name]=dict(logLoss=float(loss[name].mean()),flagged=float(selected.mean()),precision=float(Y[selected].mean()),
                         recall=float(Y[selected].sum()/sum(Y)))
    opening=[(loss["base"][G==s]-loss["rich"][G==s]).mean() for s in sorted(set(G))]
    rng=np.random.default_rng(319802731)
    ci=np.quantile(rng.choice(opening,size=(10000,len(opening)),replace=True).mean(1),[.025,.975])
    rich=stats["rich"]
    passed=(.05<=rich["flagged"]<=.20 and rich["precision"]>=2*Y.mean() and
            rich["logLoss"]<=.95*stats["base"]["logLoss"] and ci[0]>0)
    report=dict(trainTurns=len(y),evaluationTurns=len(Y),trainSeeds=len(set(g)),evalSeeds=len(set(G)),
        prevalence=float(Y.mean()),models=stats,pairedLossReduction95=ci.tolist(),passes=bool(passed))
    (out/"result.json").write_text(json.dumps(report,indent=2)+"\n");print(report)
if __name__=="__main__":
    with compute_slot("Forecast opposing private pool from own private information"):run()
