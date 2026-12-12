"""Compare a terminal-trained actor with an exploration-rate-matched constant policy."""
import gzip
import json
from pathlib import Path
import sys
from collections import Counter

import numpy as np


def read_rows(folder):
    result=json.loads((folder/"result.json").read_text())
    with gzip.open(folder/"game.json.gz","rt") as f:game=json.load(f)
    opening=" ".join(row["move"] for row in game["trace"][:8])
    rows=[]
    for row in game["trace"][result["side"]::2]:
        if "sparringFeatures" in row:
            moves=list(row["sparringFeatures"])
            features=np.array(list(row["sparringFeatures"].values()))
            rows.append((features,moves.index(row["sparringNative"])))
    return result,opening,rows


def dist(f,native,weights):
    score=f[:,0]+4*f[:,1]+f@weights
    e=np.exp(score-score.max());p=.5*e/e.sum();p[native]+=.5
    return p


def review(study):
    w=np.array(json.loads((study/"update-2.json").read_text())["weights"])
    training=[r for d in sorted(study.glob("train-*")) for r in read_rows(d)[2]]
    initial=np.zeros_like(w)
    def rate(weights):return np.mean([1-dist(f,n,weights)[n] for f,n in training])
    target=rate(w)
    lo,hi=-15.,15.
    for _ in range(60):
        mid=(lo+hi)/2;scalar=initial.copy();scalar[0]=mid
        if rate(scalar)>target:lo=mid
        else:hi=mid
    scalar[0]=(hi+lo)/2
    assert abs(rate(scalar)-target)<1e-9
    result={}
    for cohort in ("initial","trained"):
        groups=[];measures=[];counts=Counter()
        for d in sorted(study.glob("test-*-"+cohort)):
            _,opening,rows=read_rows(d)
            groups.append(opening)
            for x,n in rows:
                full=dist(x,n,w);bias=dist(x,n,scalar);prior=dist(x,n,initial)
                other=list(set(range(len(x)))-{n})
                counts["rankableAlternatives"]+=len(other)>1
                counts["reorderedAlternatives"]+=other[full[other].argmax()]!=other[bias[other].argmax()]
                measures.append([1-full[n],1-prior[n],.5*abs(full-prior).sum(),.5*abs(full-bias).sum()])
        result[cohort]=dict(decisions=len(measures),distinctOpeningPrefixes=len(set(groups)),
                            mean=dict(zip(("trainedDeparture","initialDeparture","tvVsInitial","tvVsMatchedBias"),np.mean(measures,axis=0))),
                            maxTvVsMatchedBias=np.max(np.array(measures)[:,3]),**counts)
    return dict(heldOut=result,trainingDecisions=len(training),targetDeparture=target,matchedNativeLogit=float(scalar[0]),
                scope="Exploratory within-state comparison. Terminal scores are not used to fit the bias control.")


if __name__=="__main__":
    report=review(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x") as f:json.dump(report,f,indent=2)
    print(json.dumps(report))
