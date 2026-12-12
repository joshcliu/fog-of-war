"""Fit on archived V6 trajectories, seal private move choices, then join terminal forks."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_king_horizon.fit import TRAIN, TEST, inventory, sha
from benchmarks.v6_paired_preference.model import samples
from benchmarks.v6_trajectory_value.study import collect_private_forks, opening, TARGET, LABELS, gz
from benchmarks.v6_piece_survival import model

HERE=Path(__file__).resolve().parent
OUT=ROOT/"results/local-v6-piece-survival-2026-11-21-v1"
NAMES=("current","coarse","survival")


def save(name,obj):
    with (OUT/name).open("x") as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write("\n")


def roster(forks):
    tests=list(inventory(TEST))
    forbidden={r["opening"] for r in tests}
    fork_open={x["opening"] for x in forks.values()}
    slots=json.loads((ROOT/"results/sketch5-v6-forced-pairs-2026-11-20-v1/protocol.json").read_bytes())["slots"]
    fork_seed={s for slot in slots if slot["id"] in forks for s in slot["prefixSeeds"]+slot["futureSeeds"]}
    seeds={r["seed"] for r in tests}|fork_seed
    why=Counter()
    def select(rows,train):
        selected=[]; seen=set()
        for r in rows:
            if r["failed"] or r["plies"]<=6:
                why["forfeitOrTooShort"]+=1
            elif train and (r["opening"] in forbidden or opening(r["opening"].split()) in fork_open or r["seed"] in seeds):
                why["heldOutSeedOrOpening"]+=1
            elif r["full"] in seen:
                why["duplicate"]+=1
            else:
                seen.add(r["full"])
                selected.append(r)
        return selected
    return select([r for panel in TRAIN for r in inventory(panel)],True), select(tests,False),dict(why)


def observations(row):
    assert sha(ROOT/row["path"])==row["pin"]
    return model.extract(gz(ROOT/row["path"]))


def training(rows):
    families=Counter(r["opening"] for r in rows)
    freq=defaultdict(lambda: [0.,0.])
    counts=Counter()
    for r in rows:
        pos=observations(r)
        assert pos
        counts["positions"]+=len(pos)
        counts["rightCensoredPositions"]+=r["plies"]-len(pos)
        unit=1/(len(families)*families[r["opening"]]*len(pos))
        for pieces in pos:
            for key,_,captured in pieces:
                freq[key][captured]+=unit/len(pieces)
                counts["pieceExamples"]+=1
                counts["captured"]+=captured
    weights=[model.fit(freq,w) for w in (model.COARSE_WIDTH,len(model.vector(next(iter(freq)))))]
    return model.Forecast(weights),dict(counts)


def test(rows,forecast):
    groups=defaultdict(list)
    count=Counter()
    for r in rows:
        measures=[]
        pos=observations(r)
        for pieces in pos:
            brier=np.zeros(3); residual=np.zeros(3)
            for key,value,captured in pieces:
                p=forecast.capture(key)
                brier+=(p-captured)**2
                residual+=value*(captured-p)
            measures.append([brier/len(pieces),residual**2])
            count["pieceExamples"]+=len(pieces)
        groups[r["opening"]].append(np.mean(measures,axis=0))
        count["positions"]+=len(pos)
    a=np.stack([np.mean(x,axis=0) for x in groups.values()])
    raw=a.mean(axis=0)
    delta=a[:,0,1]-a[:,0,2]
    rng=np.random.default_rng(226111)
    ci=np.quantile(rng.choice(delta,(10000,len(delta))).mean(axis=1),[.025,.975])
    return dict(openings=len(a),counts=dict(count),brier=dict(zip(NAMES,raw[0].tolist())),
                netMaterialMSE=dict(zip(NAMES,raw[1].tolist())),pairedBrierGainCI=ci.tolist(),
                passed=bool(len(a)>=20 and ci[0]>0 and raw[1,2]<min(raw[1,:2])))


def decide(case,forecast):
    data=case["data"]
    moves=[data["row"][k] for k in ("move","pairAlternative")]
    roots,_=samples(data["weightedSearchRoots"])
    utilities=np.zeros((2,3))
    focal=case["side"]==0
    for fen,mass in roots:
        b=referee.FowBoard(fen)
        assert b.turn==focal
        for j,action in enumerate(moves):
            child=b.copy(stack=False)
            child.push(child.parse_uci(action))
            end=referee.outcome(child,Counter())
            if end:
                values=np.full(3,TARGET[end[0]])
            else:
                views=[referee.observation(child,s) for s in (False,True)]
                values=np.tanh(forecast.balance(model.features(child,views))/6.)
            utilities[j]+=mass*(1 if focal else -1)*values
    points=(utilities+1)/2
    return dict(moves=moves,roots=len(roots),scores=points.tolist(),opening=case["opening"],
                switches=dict(zip(NAMES,(points[1]-points[0]>.03).tolist())))


def grade(decisions):
    labels={r["id"]:r for r in json.loads(LABELS.read_bytes())["cases"] if r["opponent"]=="candidate"}
    assert decisions.keys()==labels.keys()
    groups=defaultdict(list)
    changes=set()
    for key,d in decisions.items():
        label=labels[key]
        assert d["opening"]==label["opening"] and len(label["samples"])==4
        a,b=np.mean(label["samples"],axis=0)
        groups[d["opening"]].append([a,*[b if d["switches"][k] else a for k in NAMES]])
        if d["switches"]["survival"]:
            changes.add(d["opening"])
    x=np.stack([np.mean(v,axis=0) for v in groups.values()])
    means=x.mean(axis=0)
    gains=x[:,-1]-x[:,0]
    ci=np.quantile(np.random.default_rng(226111).choice(gains,(10000,len(gains))).mean(axis=1),[.025,.975])
    return dict(forks=len(labels),openings=len(groups),switchedOpenings=len(changes),
                pointsPerOpening=dict(zip(("native",*NAMES),means.tolist())),gainCI=ci.tolist(),
                failedBranches=sum(r["failed"] for r in labels.values()),
                passed=bool(len(changes)>=6 and means[-1]-means[0]>=.03 and means[-1]>max(means[1:3])))


def main():
    OUT.mkdir(exist_ok=False)
    forks=collect_private_forks()
    fit,hold,excluded=roster(forks)
    save("inventory.json",dict(fit=fit,hold=hold,excluded=excluded,design=sha(HERE/"design.md"),
                               code={p.name:sha(p) for p in (HERE/"model.py",HERE/"study.py")}))
    forecast,counts=training(fit)
    save("model.json",dict(weights=[w.tolist() for w in forecast.weights],counts=counts,
                          inventory=sha(OUT/"inventory.json")))
    holdout=test(hold,forecast)
    save("held-out.json",holdout)
    decisions={key:decide(case,forecast) for key,case in forks.items()}
    save("sealed-choices.json",decisions)
    graded=grade(decisions)
    save("summary.json",dict(trainingGames=len(fit),testGames=len(hold),training=counts,holdout=holdout,
                             forks=graded,eligible=holdout["passed"] and graded["passed"],
                             sealedChoicesSHA256=sha(OUT/"sealed-choices.json"),labelSHA256=sha(LABELS)))
    print(json.dumps(graded))


if __name__=="__main__":
    with compute_slot("Train and assess V6 six-ply material survival"):
        main()
