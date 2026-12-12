"""Postgame comparison on exactly the scored private decisions, with the actual board revealed."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_king_horizon import fit
from benchmarks.v6_king_horizon.private_audit import cases

def evaluate():
    sealed=json.loads((fit.OUT/"sealed-private-forecasts.json").read_bytes())
    assert (fit.OUT/"private-forecast-audit.json").is_file()
    seats=defaultdict(list)
    for seat in sealed["rows"]:
        seats[seat["id"]].append(seat)
    models=json.loads((fit.OUT/"model.json").read_bytes())["models"]
    assert fit.sha(fit.OUT/"model.json")==sealed["model"]
    sums=defaultdict(list)
    labels=Counter()
    for spec,path,game in cases():
        if game.get("failedSide"):
            continue
        _,x,y=fit.extract([dict(path=str(path))])[0]
        p=[fit.predict(fit.inputs(x,len(w)-3),np.array(w)) for w in models]
        terminal=np.eye(4)[fit.CLASSES[game["result"]]]
        actual=[np.vstack([v,terminal]) for v in p]
        events=np.r_[y,fit.CLASSES[game["result"]]]
        rows=[]
        for seat in seats[spec["id"]]:
            assert seat["replay"]==fit.sha(path)
            for r in seat["rows"]:
                index=r["ply"]-1
                target=events[index]
                observed=np.eye(4)[target]
                labels[int(target)]+=1
                forecasts=np.vstack([*[v[index] for v in actual],r["predictions"]["128"]])
                rows.append(np.r_[np.square(forecasts-observed).sum(axis=1),1-forecasts[:,0],float(target!=0)])
        if rows:
            sums[spec["seed"]].append(np.mean(rows,axis=0))
    per_family=np.stack([np.mean(v,axis=0) for v in sums.values()])
    v=per_family.mean(axis=0)
    result=dict(classes=dict(labels),rows=sum(labels.values()),families=len(sums),
                armOrder=["actualCoarse","actualGeometry","privateCoarse","privateGeometry"],
                brier=v[:4].tolist(),predictedEndingRate=v[4:8].tolist(),observedEndingRate=float(v[8]),
                role="Post-hoc same-position comparison. Both real-board models receive privileged information after sealing and grading all private forecasts.")
    fit.save("private-actual-reference.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("Postgame phase and starting-world calibration audit"):
        evaluate()

