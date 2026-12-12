"""Fit conditional conversion rates and compare them on independent game families."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.conversion_data import DESIGN, THRESHOLDS, read, save, sha


def family_ids(games):
    # Colour-reversed games can share a seed with different actual openings.
    parent = list(range(len(games)))
    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    seen = {}
    for i, game in enumerate(games):
        keys = [("opening", game["opening"])]
        if "seed" in game:
            keys.append(("seed", game["seed"]))
        for key in keys:
            other = seen.setdefault(key, i)
            parent[find(other)] = find(i)
    return [find(i) for i in range(len(games))]


def interval(games, values, seed):
    cells = defaultdict(list)
    for family,value in zip(family_ids(games), values, strict=True):
        cells[family].append(value)
    sums = np.asarray([sum(rows) for rows in cells.values()])
    sizes = np.asarray([len(rows) for rows in cells.values()])
    rng = np.random.default_rng(seed)
    reps = []
    for _ in range(20):
        indices = rng.integers(len(sizes), size=(250, len(sizes)))
        reps.extend(sums[indices].sum(axis=1)/sizes[indices].sum(axis=1))
    return dict(mean=float(np.mean(values)), families=len(sizes),
                interval=np.quantile(reps,[.025,.975]).tolist())


def build_arrays(games):
    rows = [(i,row) for i,g in enumerate(games) for row in g["examples"]]
    owners = np.array([i for i,_ in rows])
    weights = np.array([1/len(games[i]["examples"]) for i,_ in rows])
    x = np.array([r["x"] for _,r in rows])
    y = np.array([r["y"] for _,r in rows])
    event = np.array([r["event"] for _,r in rows])
    return owners, x, y, event, weights


def logistic(z):
    return 1/(1+np.exp(-np.clip(z,-45,45)))


def softmax(z):
    exp = np.exp(z-z.max(axis=1,keepdims=True))
    return exp/exp.sum(axis=1,keepdims=True)


def fit_head(x, target, weights):
    weights = weights/weights.sum()
    if target.ndim == 1:
        target = target[:, None]
    multi = target.shape[1] > 1
    penalty = np.eye(x.shape[1])*.01
    penalty[0,0] = 0.
    bound = (.5 if multi else .25) * (x.T@(weights[:, None]*x)) + penalty
    inv_bound = np.linalg.inv(bound + np.eye(x.shape[1])*1e-9)
    params = np.zeros((x.shape[1],target.shape[1]))
    for _ in range(1500):
        probs = softmax(x@params) if multi else logistic(x@params)
        grad = x.T@(weights[:,None]*(probs-target))+penalty@params
        if np.max(np.abs(grad)) < 1e-7:
            break
        params -= inv_bound@grad
    if not np.isfinite(params).all() or np.max(np.abs(grad))>=2e-5:
        raise ValueError(f"fit convergence error {np.max(np.abs(grad))}")
    return params


def transform(x, center, scale):
    return np.column_stack((np.ones(len(x)), (x-center)/scale))


def fit(games):
    owners, x, y, event, weights = build_arrays(games)
    center = np.average(x, axis=0, weights=weights)
    scale = np.maximum(.05,np.sqrt(np.average((x-center)**2, axis=0, weights=weights)))
    a = transform(x,center,scale)
    active = event==3
    n = np.bincount(owners[active],minlength=len(games))
    survivor_weights = 1/n[owners[active]]
    params = dict(center=center, scale=scale,
                  direct=fit_head(a,y,weights),
                  scalar=fit_head(a[:, [0,-1]],y,weights),
                  event=fit_head(a,np.eye(4)[event],weights),
                  survivor=fit_head(a[active],y[active],survivor_weights))
    return {key: value.tolist() for key,value in params.items()}


def predictions(model,x):
    a = transform(x,model["center"],model["scale"])
    p = softmax(a@model["event"])
    conditional = logistic(a@model["survivor"]).ravel()
    scores = dict(raw=(1+x[:,-1])/2, scalar=logistic(a[:,[0,-1]]@model["scalar"]).ravel(),
                  direct=logistic(a@model["direct"]).ravel(),
                  hazard=p[:,0]+.5*p[:,2]+p[:,3]*conditional)
    assert np.allclose(p.sum(axis=1),1) and all(np.all((v>=0)&(v<=1)) for v in scores.values())
    return p,scores


def grade(games, model, train_freq, seed):
    games = [g for g in games if g["examples"]]
    owners,x,y,event,weights = build_arrays(games)
    p,scores = predictions(model,x)
    error = {k:np.bincount(owners,weights=(pred-y)**2*weights) for k,pred in scores.items()}
    event_errors = np.sum((p-np.eye(4)[event])**2,axis=1)
    freq_errors = np.sum((train_freq-np.eye(4)[event])**2,axis=1)
    return dict(games=len(games), examples=len(x),
                brier={k:float(np.mean(v)) for k,v in error.items()},
                eventBrier=float(np.average(event_errors,weights=weights)),
                eventFrequencyControl=float(np.average(freq_errors,weights=weights)),
                hazardMinusDirect=interval(games, error["hazard"]-error["direct"],seed),
                eventCounts=dict(Counter(map(str,event.tolist()))))


def first_crossings(games, seed):
    result = {}
    for t in THRESHOLDS:
        hits = [(game,r) for game in games for r in game["thresholds"] if r["threshold"]==t]
        if not hits:
            result[str(t)] = {"observations":0}
            continue
        def stats(rows):
            if not rows:
                return dict(n=0)
            pts = [r["points"] for _,r in rows]
            return dict(n=len(rows), wins=pts.count(1.),draws=pts.count(.5),losses=pts.count(0.),
                        meanPoints=float(np.mean(pts)), materialForecast=float(np.mean(
                            [(1+math.tanh(-r["deficit"]/5))/2 for _,r in rows])))
        row = stats(hits)
        row["meanWithFamilyInterval"] = interval([g for g,_ in hits],[r["points"] for _,r in hits],seed)
        if t==10:
            row["turnOfTrailingSide"] = {str(k):stats([(g,r) for g,r in hits if r["toMove"]==k]) for k in (False, True)}
            row["persistedFourPlies"] = {str(k):stats([(g,r) for g,r in hits if r["persisted"]==k]) for k in (False,True)}
            if all(g["split"]=="linux" for g,_ in hits):
                row["byBot"]={p:stats([(g,r) for g,r in hits if r["player"]==p]) for p in sorted({r["player"] for _,r in hits})}
        result[str(t)] = row
    return result


def main():
    p=read(DESIGN);out=ROOT/p["output"]
    assert read(out/"protocol.json")==p and read(out/"collection.json")["rows"]==sha(out/"rows.jsonl")
    rows=[json.loads(l) for l in (out/"rows.jsonl").open()]
    assert len(rows)==len(read(out/"roster.json"))
    valid=[g for g in rows if g["validated"]]
    panels={split:[g for g in valid if g["split"]==split] for split in ("train","validation","test","linux")}
    model=fit(panels["train"])
    path=out/"coefficients.json"
    if path.exists():
        assert read(path)==model
    else:
        save(path,model)
    model=read(path)
    _,_,_,event,w=build_arrays(panels["train"])
    freq=np.bincount(event,weights=w,minlength=4)/w.sum()
    tests={k:grade(panels[k],model,freq,p["seed"]) for k in ("validation","test","linux")}
    passed=all(r["brier"]["hazard"]<min(r["brier"]["direct"],r["brier"]["raw"]) for r in tests.values())
    passed &= all(tests[k]["hazardMinusDirect"]["interval"][1]<0 for k in ("test","linux"))
    passed &= tests["linux"]["hazardMinusDirect"]["families"]>=8
    result=dict(model=sha(path),fitSource=sha(Path(__file__)),collection=sha(out/"rows.jsonl"),
                included=dict(Counter(g["split"] for g in valid)),
                rejected=[{k:g[k] for k in ("path","split","reason")} for g in rows if not g["validated"]],
                skips=dict(sum((Counter(g["skips"]) for g in valid),Counter())),
                trainEventFrequency=freq.tolist(), tests=tests, passed=bool(passed),
                deficits={k:first_crossings(group,p["seed"]) for k,group in
                          (("public",[g for g in valid if g["split"]!="linux"]),("linux",panels["linux"]))})
    save(out/"review.json",result)
    print(json.dumps(dict(test=tests,passed=bool(passed),rejected=len(result["rejected"]))))


if __name__=="__main__":
    with compute_slot("fit and test competing fog conversion rates"):
        main()
