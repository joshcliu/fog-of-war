"""Re-fit with explicit reductions to verify the optimized linear-algebra result."""
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.study import PROTOCOL, load
from benchmarks.submission_composition.study import read, save, sha


def check(games, model):
    d=len(model["features"])
    X, y, offset, weights=[],[],[],[]
    for game in games:
        for _, moves, rows, offsets, _, _, labels in game["rows"]:
            X.extend(row[:d] for row in rows)
            offset.extend(offsets)
            y.extend(labels)
            weights.extend([1./len(games)/len(game["rows"])/len(moves)]*len(moves))
    X=np.asarray(X)
    w, y, offset=map(np.asarray,(weights,y,offset))
    assert all(np.isfinite(x).all() for x in (X,w,y,offset))
    mu=np.sum(w[:,None]*X,axis=0)
    scale=np.maximum(.001, np.sqrt(np.sum(w[:,None]*(X-mu)**2,axis=0)))
    np.testing.assert_allclose(mu,model["mean"],rtol=1e-9,atol=1e-10)
    np.testing.assert_allclose(scale,model["scale"],rtol=1e-9,atol=1e-10)
    X=np.column_stack((np.ones(len(w)),(X-mu)/scale))
    beta=np.asarray([model["intercept"],*model["weights"]])
    penalty=np.full(d+1,.0005)
    penalty[0]=0.
    z=offset+np.sum(X*beta,axis=1)
    p=1/(1+np.exp(-np.clip(z,-40,40)))
    loss=np.sum(w*(np.logaddexp(0,z)-y*z)) + .5*np.sum(penalty*beta**2)
    grad=np.sum(X*(w*(p-y))[:,None],axis=0)+penalty*beta
    assert np.max(np.abs(grad))<1e-8 and abs(loss-model["objective"])<1e-10
    return dict(rows=len(w),maxAbsoluteGradient=float(np.max(np.abs(grad))),objective=float(loss),
                differenceFromRecordedObjective=float(loss-model["objective"]))


if __name__=="__main__":
    with compute_slot("independent finite numerical checks on the fitted danger models"):
        plan=read(PROTOCOL)
        out=ROOT/plan["output"]
        sources=read(out/"training.json")
        games=load(plan["training"])
        assert [(g["id"],g["trace"]) for g in games]==[(g["id"],g["trace"]) for g in sources["traces"]]
        result={n:check(games,m) for n,m in read(out/"model.json").items()}
        save(out/"numeric-audit.json",dict(model=sha(out/"model.json"),results=result))
        print(result)
