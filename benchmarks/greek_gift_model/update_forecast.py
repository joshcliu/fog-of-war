"""Qualify a private, action-dependent forecast of the next turn's charged clock."""
from collections import Counter, defaultdict
from hashlib import sha256
from math import expm1, isfinite, log1p, log2
from pathlib import Path
import json
import random
from statistics import mean, median

import numpy as np
from benchmarks.greek_gift_model.concealment_forks import STUDY, load_replay
from benchmarks.greek_gift_model.prepare_defense import OUT, ROOT, compute_slot, hash_file, read, save

DESIGN = Path(__file__).with_name("update_forecast_protocol.json")
MODEL_NAMES = ("current", "hiddenPaths")


def load_cases():
    sealed = read(OUT/"next-belief/sealed.json")
    split = {r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    rows = []
    for folder in sorted((STUDY/"pilot").glob("*/decision.json")):
        case = folder.parent
        move = read(folder)
        p = sealed[case.name]
        opening = read(case/"enrollment.json")["opening"]
        ply = move["ply"]
        side = ply % 2
        trace = move["row"]
        base = [log2(1+trace["positions"]), log1p(trace["beliefSeconds"]), ply/40., trace["bank"]/180.,
                log2(1+p["unique"])]
        if case.name in split:
            assert split[case.name]==opening
        for arm, action in enumerate(p["moves"]):
            paths = p["paths"][arm] or 0.
            for rep in range(4):
                game = load_replay(case/f"r{rep}-{'ab'[arm]}.json.gz")
                frames=game["frames"]
                assert frames[ply+1]["move"]==action and game["outcome"]["failedSide"] is None
                ended = len(frames)<=ply+3
                seconds = 0. if ended else frames[ply+2]["clocks"][side]+2-frames[ply+3]["clocks"][side]
                assert seconds>=0 and isfinite(seconds)
                rows.append(dict(id=case.name,family=opening,arm=arm,rep=rep,test=case.name in split,ended=ended,
                                 seconds=seconds,base=base,extra=log2(1+paths)))
    assert len(rows)==186*8
    return rows


def weights(rows):
    groups=Counter(r["family"] for r in rows)
    return np.asarray([1/(groups[r["family"]]*len(groups)) for r in rows])


def matrix(rows, name):
    return np.asarray([r["base"] + ([r["extra"]] if name=="hiddenPaths" else []) for r in rows])


def fit(train, calibration, name):
    x = matrix(train,name)
    y = np.log1p([r["seconds"] for r in train])
    w = weights(train)
    center=w@x
    scale=np.sqrt(w@((x-center)**2))
    scale[scale<1e-10]=1.
    z=(x-center)/scale
    bias=w@y
    coeff=np.linalg.solve(z.T@(w[:,None]*z)+.05*np.eye(z.shape[1]),z.T@(w*(y-bias)))
    def score(rows):
        return bias+(matrix(rows,name)-center)@ (coeff/scale)
    residual=np.log1p([r["seconds"] for r in calibration])-score(calibration)
    order=np.argsort(residual)
    cum=np.cumsum(weights(calibration)[order])
    q=float(residual[order[np.searchsorted(cum,.90)]])
    return (dict(mean=center.tolist(),scale=scale.tolist(),coeff=coeff.tolist(),bias=float(bias),residual=q),
            lambda batch:np.maximum(0.,np.expm1(score(batch)+q)))


def evaluate(rows):
    w=weights(rows)
    y=np.array([r["seconds"] for r in rows])
    groups=defaultdict(list)
    high = y>5.
    out={}
    for name in MODEL_NAMES:
        q=np.array([r[name] for r in rows]);miss=y-q
        loss=np.maximum(.9*miss,-.1*miss)
        out[name]=dict(pinball=float(w@loss),coverage=float(w@(miss<=0)),medianPrediction=median(q),
                       meanExpensiveUnder=float(w[high]@np.maximum(0.,miss[high])/sum(w[high])) if high.any() else None)
        for row,val in zip(rows,loss):
            groups[row["family"],name].append(val)
    fams=sorted({r["family"] for r in rows})
    deltas=[mean(groups[f,"current"])-mean(groups[f,"hiddenPaths"]) for f in fams]
    rng=random.Random(2472950031)
    draws=sorted(mean(rng.choices(deltas,k=len(deltas))) for _ in range(4000))
    lo,hi=draws[99],draws[3899]
    a,b=out["current"],out["hiddenPaths"]
    relative=1-b["pinball"]/a["pinball"]
    expensive_families=len({r["family"] for r in rows if r["seconds"]>5})
    paired=defaultdict(lambda:defaultdict(list))
    for r in rows:
        paired[r["id"]][r["arm"]].append(r)
    ranks=[]
    for arms in paired.values():
        predicted=arms[1][0]["hiddenPaths"]-arms[0][0]["hiddenPaths"]
        actual=mean(r["seconds"] for r in arms[1])-mean(r["seconds"] for r in arms[0])
        if predicted and actual:
            ranks.append(predicted*actual>0.)
    passed=(relative>=.10 and lo>0 and b["coverage"]>=.80 and sum(high)>=20 and expensive_families>=5
            and b["meanExpensiveUnder"]<=a["meanExpensiveUnder"])
    return dict(arms=out,relativeReduction=relative,absoluteInterval=[lo,hi], medianActual=median(y),
                expensive=int(sum(high)),expensiveFamilies=expensive_families,ended=sum(r["ended"] for r in rows),
                rankingsCorrect=sum(ranks),nonTiedRankings=len(ranks),families=len(fams),branches=len(rows),advance=bool(passed))


def main():
    out=ROOT/"results"/read(DESIGN)["study"]
    out.mkdir(exist_ok=False)
    rows=load_cases()
    earlier=[r for r in rows if not r["test"]]
    test=[r for r in rows if r["test"]]
    families=sorted({r["family"] for r in earlier},key=lambda f:sha256(f.encode()).hexdigest())
    held=set(families[::4])
    assert len(families)==57 and len(test)==78*8 and set(families).isdisjoint(r["family"] for r in test)
    train=[r for r in earlier if r["family"] not in held]
    calibration=[r for r in earlier if r["family"] in held]
    models={}
    for name in MODEL_NAMES:
        models[name],predict=fit(train,calibration,name)
        for row,prediction in zip(test,predict(test)):
            row[name]=float(prediction)
    summary=evaluate(test)
    receipt=out/"heldout.json"
    save(receipt,test)
    save(out/"result.json",dict(protocol=hash_file(DESIGN),implementation=hash_file(Path(__file__)),
         sealed=hash_file(OUT/"next-belief/sealed.json"),receipts=hash_file(receipt),models=models,
         fitFamilies=sorted(set(families)-held),calibrationFamilies=sorted(held),**summary))
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    with compute_slot("Check whether privately predicted hidden paths forecast next-turn costs"):
        main()
