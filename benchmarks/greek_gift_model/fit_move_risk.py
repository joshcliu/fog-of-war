"""Fit and validate a move-risk predictor from historical defender views."""
from collections import Counter
import os
from pathlib import Path
import sys
import time

for variable in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","VECLIB_MAXIMUM_THREADS"):
    os.environ[variable]="2"
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.move_risk import choices
from benchmarks.greek_gift_model.prepare_defense import hash_file, prepare_game
from benchmarks.greek_gift_model.qualify_opening import DATA,HERE,OUT,PLAN,compute_slot,read,save
from benchmarks.public_policy.private_stream import export_actor
from hashlib import sha256


def roster():
    enrolled=sorted(read(DATA/"selection.json"),key=lambda g:sha256(g["id"].encode()).digest())
    groups=[]
    for version,n in ((25,128),(27,64),(28,64),(29,64)):
        eligible=[g for g in enrolled if g[("white" if g["white"]=="Greek Gift" else "black")+"Version"]==version]
        groups.extend((g,"fit" if i<n else "validation") for i,g in enumerate(eligible[:n+24]))
    assert len(groups)==416 and len({g["id"] for g,_ in groups})==416
    return groups


def encode(game,side):
    _, labels=prepare_game(game,side)
    targets={r["ply"]:r for r in labels if len(r["legal"])>1}
    if not targets:
        return None
    x,y,w=[],[],[]
    for row in export_actor(game,side):
        f=row["features"]
        label=targets.get(f["ply"])
        if label is None:
            continue
        assert label["legal"]==f["legal"]
        x.extend(choices(f))
        lost=set(label["loses"])
        y.extend(float(move in lost) for move in f["legal"])
        w.extend([1/(len(targets)*len(f["legal"]))]*len(f["legal"]))
    assert abs(sum(w)-1)<1e-8
    return np.array(x,dtype=np.float32),np.array(y,dtype=np.float64),np.array(w,dtype=np.float64)


def probability(x,coef):
    return 1/(1+np.exp(-np.clip(x@coef,-50,50)))


def fit(x,y,w):
    w=w/w.sum()
    regularization=np.full(x.shape[1],.0005)
    regularization[0]=0.
    coef=np.zeros(x.shape[1])
    for _ in range(35):
        p=probability(x,coef)
        grad=x.T@(w*(p-y))+regularization*coef
        curvature=w*p*(1-p)
        hessian=x.T@(x*curvature[:,None])+np.diag(regularization)
        step=np.linalg.solve(hessian,grad)
        if abs(step).max()<1e-7:
            break
        # Backtrack on the same regularized objective for extreme initial logits.
        def objective(beta):
            logits=x@beta
            return np.dot(w,np.logaddexp(0,logits)-y*logits)+.5*np.dot(regularization,beta**2)
        previous=objective(coef)
        scale=1.
        while scale>1e-7 and objective(coef-scale*step)>previous:
            scale/=2
        coef-=scale*step
    return coef


def metrics(y,p,w):
    p=np.clip(p,1e-12,1-1e-12)
    return dict(brier=float(np.average((p-y)**2,weights=w)),
                logLoss=float(np.average(-y*np.log(p)-(1-y)*np.log1p(-p),weights=w)))


def train_validate():
    old={r["id"]:ROOT/r["file"] for r in read(ROOT/PLAN["historicalPilot"]["archive"])}
    datasets={"fit":[],"validation":[]}
    provenance=[]
    for g,split in roster():
        gid=g["id"]
        path=old.get(gid,DATA/"replays"/(gid+".json"))
        if not path.exists() and (DATA/"manifest.json").exists():
            lookup={r["id"]:r["path"] for r in read(DATA/"manifest.json")["games"]}
            path=ROOT/lookup[gid]
        while not path.exists():
            if (DATA/"manifest.json").exists():
                lookup={r["id"]:r["path"] for r in read(DATA/"manifest.json")["games"]}
                path=ROOT/lookup[gid]
                if not path.is_file():
                    raise ValueError("Archived roster member unavailable: "+gid)
                break
            time.sleep(10)
        game=read(path)
        assert all(game[k]==g[k] for k in ("id","white","black","whiteVersion","blackVersion","result","reason"))
        side="white" if g["black"]=="Greek Gift" else "black"
        data=encode(game,side)
        provenance.append(dict(id=gid,group=split,sha256=hash_file(path),rows=len(data[0]) if data else 0))
        if data is not None:
            datasets[split].append(data)
    fit_x,fit_y,fit_w=map(np.concatenate,zip(*datasets["fit"]))
    val_x,val_y,val_w=map(np.concatenate,zip(*datasets["validation"]))
    coef=fit(fit_x,fit_y,fit_w)
    # Column six indicates a moving king, following intercept + pnbrq.
    base=fit(fit_x[:,[0,6]],fit_y,fit_w)
    p=probability(val_x,coef)
    observed=metrics(val_y,p,val_w)
    baseline=metrics(val_y,probability(val_x[:,[0,6]],base),val_w)
    bands=[]
    for low,high in zip((0,.05,.10,.25,.50,.75),(.05,.10,.25,.50,.75,1.00001)):
        ix=(p>=low)&(p<high)
        bands.append(dict(lower=low,upper=min(1,high),rows=int(ix.sum()),losses=int(val_y[ix].sum()),
                          forecast=float(np.average(p[ix],weights=val_w[ix])) if ix.any() else None,
                          observed=float(np.average(val_y[ix],weights=val_w[ix])) if ix.any() else None))
    report=dict(qualified=all(observed[k]<baseline[k] for k in observed),model=observed,baseline=baseline,
                bands=bands,eligibleGames={k:len(v) for k,v in datasets.items()},fitMoves=len(fit_x),validationMoves=len(val_x),
                fitPositiveMoves=int(fit_y.sum()),validPositiveMoves=int(val_y.sum()),
                roster=provenance,coef=coef.tolist(),baselineCoef=base.tolist(),
                codeHashes={s:hash_file(HERE/s) for s in ("move_risk_protocol.json","move_risk.py","fit_move_risk.py","prepare_defense.py")})
    save(OUT/"private-defense-model.json",report)
    print({k:report[k] for k in ("qualified","model","baseline","eligibleGames","fitMoves","validationMoves")},flush=True)


if __name__=="__main__":
    with compute_slot("Fit a private move-risk model on earlier Greek Gift games"):
        train_validate()
