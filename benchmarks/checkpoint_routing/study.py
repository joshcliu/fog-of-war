"""Offline identification and support test for choosing a complete chess engine from private play."""
from collections import Counter, defaultdict
from math import log
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN=Path(__file__).with_name("design.json")
ARMS=("release","live")
OPS=("auxiliary","misty-opening")


def assemble(panel):
    pairs=defaultdict(dict)
    manifests={}
    for arm,study in panel.items():
        root=ROOT/"results"/study
        assert (root/"independent-review.json").is_file()
        manifests[arm]=sha(root/arm/"package/package-manifest.json")
        plan=read(root/"protocol.json")
        for game in plan["games"]:
            if game["stage"]!="population" or game["arm"]!=arm or game["opponent"] not in OPS:
                continue
            pair=pairs[game["opponent"],game["seed"],game["color"]]
            folder=root/arm/game["id"]/"game"
            assert arm not in pair and read(folder/"spec.json")==game and read(folder/"audit.json")["passed"]
            pair[arm]=folder
    assert len(pairs)==48 and all(set(x)==set(ARMS) for x in pairs.values())
    return sorted(pairs.items()),manifests


def transcript(folder,side):
    events=read(folder/"replay.json")["protocol"]["events"]
    views=[]; own=[]
    for e in events:
        if e["side"]!=side:
            continue
        msg=e["text"]
        if e["direction"]=="input":
            if len(msg)==64 and set(msg)<=set("PNBRQKpnbrqk?-"):
                views.append(msg)
            elif len(own)==3 and msg.replace(".","",1).isdigit():
                assert len(views)==7+int(side=="black") and len(own)==3
                return dict(views=views,moves=own)
        elif msg.startswith("move "):
            own.append(msg[5:])
    return None


def distance(a,b):
    assert len(a["views"])==len(b["views"])
    return sum(x!=y for u,v in zip(a["views"],b["views"]) for x,y in zip(u,v)) + sum(x!=y for x,y in zip(a["moves"],b["moves"]))


def payoff(folder):
    return read(folder/"summary.json")["score"]


def train(pairs):
    examples=[]; cells=defaultdict(list)
    for (op,seed,side), folders in pairs:
        opening=transcript(folders["release"],side)
        if opening:
            examples.append(dict(op=op,side=side,opening=opening))
        cells[op+"/"+side].append(payoff(folders["live"])-payoff(folders["release"]))
    assert all(len(v)==12 for v in cells.values())
    return dict(examples=examples,gains={k:sum(v)/(len(v)+4) for k,v in cells.items()})


def propose(opening,side,fit):
    if opening is None:
        return dict(probability=.5,choice="release",completed=False)
    neighbors=sorted((distance(opening,r["opening"]),r["op"]) for r in fit["examples"] if r["side"]==side)
    radii=[op for d,op in neighbors if d<=neighbors[4][0]]
    prob=(radii.count(OPS[0])+1)/(len(radii)+2)
    estimate=prob*fit["gains"][OPS[0]+"/"+side]+(1-prob)*fit["gains"][OPS[1]+"/"+side]
    return dict(probability=prob,choice="live" if estimate>1e-12 else "release",completed=True,neighbors=len(radii))


def classification(rows):
    score=[];loss=[]
    for op in OPS:
        values=[r["probability"] if op==OPS[0] else 1-r["probability"] for r in rows if r["op"]==op]
        score.append(np.mean([float(v>.5)+.5*(v==.5) for v in values]))
        loss.append(np.mean([-log(v) for v in values]))
    return dict(balancedAccuracy=float(np.mean(score)),logLoss=float(np.mean(loss)),baselineLogLoss=log(2))


def audit(pairs,predictions,fit):
    rows=[]
    for ((op,seed,side),fs),q in zip(pairs,predictions,strict=True):
        assert Path(q["source"])==fs["release"].relative_to(ROOT)
        recordings={k:read(v/"replay.json") for k,v in fs.items()}
        own=transcript(fs["release"],side)
        common_private=own is not None and own==transcript(fs["live"],side)
        end=6+int(side=="black")
        same_play=all(len(r["frames"])>end for r in recordings.values()) and (
            [f["move"] for f in recordings["release"]["frames"][1:end+1]]==
            [f["move"] for f in recordings["live"]["frames"][1:end+1]])
        supported=common_private and same_play
        base=payoff(fs["release"]);live=payoff(fs["live"])
        color="live" if sum(fit["gains"][s+"/"+side] for s in OPS)>1e-12 else "release"
        labeled="live" if fit["gains"][op+"/"+side]>1e-12 else "release"
        selections=dict(router=q["choice"],color=color,labeled=labeled)
        bounds={}
        for label,arm in selections.items():
            if arm=="release" or not q["completed"]:
                bounds[label]=[base,base]
            elif supported:
                bounds[label]=[live,live]
            else:
                bounds[label]=[0.,1.]
        rows.append(dict(op=op,seed=seed,side=side,release=base,live=live,commonPrivate=common_private,
                         commonReferee=same_play,supported=supported,**q,selections=selections,bounds=bounds))
    return rows


def result(rows):
    rates=classification([r for r in rows if r["completed"]])
    keys=sorted({(r["op"],r["seed"]) for r in rows})
    draw=np.random.default_rng(3911171).integers(len(keys),size=(20000,len(keys)))
    scores={a:sum(r[a] for r in rows) for a in ARMS}
    bounds={k:[sum(r["bounds"][k][i] for r in rows) for i in (0,1)] for k in ("router","color","labeled")}
    interval={}
    for a in ARMS:
        diffs=np.array([np.mean([r["bounds"]["router"][0]-r[a] for r in rows if (r["op"],r["seed"])==k]) for k in keys])
        interval[a]=np.quantile(diffs[draw].mean(1),[.025,.975]).tolist()
    choices=Counter(r["choice"] for r in rows)
    supported=sum(r["supported"] and r["choice"]=="live" for r in rows)
    earns=(rates["logLoss"]<log(2) and supported>=4 and min(choices[a] for a in ARMS)>=4 and all(x[0]>0 for x in interval.values()))
    # Also show an always-selected engine with no conditioning on post-handoff trajectories.
    return dict(games=len(rows),reached=sum(r["completed"] for r in rows),supportedPrefixes=sum(r["supported"] for r in rows),
                commonPrivate=sum(r["commonPrivate"] for r in rows),supportedSwitches=supported,choices=dict(choices),
                recognition=rates,wholeGamePoints=scores,rangeOutOf48=bounds,pairedPessimisticDifference=interval,
                choicesByOpponent={op:dict(Counter(r["choice"] for r in rows if r["op"]==op)) for op in OPS},
                eligibleForCheckpoint=bool(earns))


def freeze(path,value):
    if path.exists():
        assert read(path)==value
    else:
        save(path,value)


def main():
    plan=read(PLAN)
    output=ROOT/"results"/plan["id"]
    with compute_slot(plan["id"]):
        training,ma=assemble(plan["development"]);transfer,mb=assemble(plan["transfer"])
        assert ma==mb and not ({k[1] for k,_ in training}&{k[1] for k,_ in transfer})
        fit=train(training)
        freeze(output/"model.json",dict(**fit,manifestHashes=ma,protocol=sha(PLAN)))
        predictions=[dict(source=str(f["release"].relative_to(ROOT)),**propose(transcript(f["release"],k[2]),k[2],fit)) for k,f in transfer]
        freeze(output/"forecasts.json",predictions)
        rows=audit(transfer,read(output/"forecasts.json"),fit)
        summary=result(rows)
        freeze(output/"review.json",dict(summary=summary,model=sha(output/"model.json"),forecasts=sha(output/"forecasts.json"),
                                        program=sha(Path(__file__)),rows=rows))
        print(json.dumps(summary))


if __name__=="__main__":
    main()
