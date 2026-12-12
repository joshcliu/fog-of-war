"""Fit the conditional model once and freeze the predictions before referee scoring."""
import math
from pathlib import Path
import numpy as np
from benchmarks.conditional_king.policy import FEATURES, controls, predict
from benchmarks.submission_composition.study import read,save,sha


def train(plan,out):
    data=[]; used=0
    for i,g in enumerate(plan["games"]):
        if g["split"]!="fit": continue
        d=out/f"game-{i:03d}"
        labels=read(d/"labels.json")
        game=[]
        for r in read(d/"private.json"):
            k=labels[str(r["ply"])]
            if len(r["squares"])<2 or k not in r["squares"]: continue
            x=np.asarray(r["x"],dtype=float)
            q=np.asarray(r["raw"])
            weight=np.zeros(len(q));weight[r["squares"].index(k)]=1.
            game.append((x-(q@x),q,weight))
        if game:
            used+=1
            data.extend([(x,q,y,1/len(game)) for x,q,y in game])
    assert len(data)>100 and used>0
    lengths=np.asarray([len(q) for _,q,_,_ in data])
    xi=np.concatenate([x for x,_,_,_ in data])
    q=np.concatenate([q for _,q,_,_ in data])
    y=np.concatenate([y for _,_,y,_ in data])
    w=np.repeat(np.asarray([v/used for _,_,_,v in data]),lengths)
    assert abs(w@y-1)<1e-9
    scale=np.sqrt((w*q)@(xi*xi)).clip(.05)
    x=xi/scale
    starts=np.r_[0,np.cumsum(lengths)[:-1]]
    index=np.repeat(np.arange(len(lengths)),lengths)
    offset=np.log(q); beta=np.zeros(x.shape[1]); m=beta.copy(); v=beta.copy()
    for t in range(1,221):
        logits=offset+x@beta
        p=np.exp(logits-np.maximum.reduceat(logits,starts)[index])
        p/=np.add.reduceat(p,starts)[index]
        gradient=x.T@(w*(p-y))+.02*beta
        m=.9*m+.1*gradient
        v=.999*v+.001*gradient**2
        beta-=.03*(m/(1-.9**t))/(np.sqrt(v/(1-.999**t))+1e-8)
    assert np.isfinite(beta).all() and np.isfinite(scale).all()
    return dict(features=FEATURES,scale=scale.tolist(),coefficients=beta.tolist(),fitGames=used,fitTurns=len(data))


def seal(plan,out,model,exports):
    sealed={}
    for i,g in enumerate(plan["games"]):
        if g["split"]!="test": continue
        d=out/f"game-{i:03d}"
        assert sha(d/"private.json")==exports[i]["private"]
        rows=[]
        for r in read(d/"private.json"):
            ctl=controls(r)
            policy=predict(r,model)
            assert np.isfinite(policy).all() and min(policy)>0
            ctl["learned"]=dict(zip(r["squares"],policy,strict=True))
            assert all(math.isclose(sum(a.values()),1.) for a in ctl.values())
            rows.append(dict(ply=r["ply"],distributions=ctl,full=r["full"],destinations=r["destinations"]))
        save(d/"predictions.json",rows)
        sealed[str(i)]=sha(d/"predictions.json")
    save(out/"sealed.json",dict(inputs=sha(out/"export-hashes.json"),model=sha(out/"model.json"),predictions=sealed))
