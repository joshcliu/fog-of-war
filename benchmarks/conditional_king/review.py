"""Use sealed predictions to assess king locations and danger from king adjacency."""
from collections import Counter,defaultdict
from statistics import mean
import math
import numpy as np
import chess
from benchmarks.submission_composition.study import read,sha


def risks(distribution, target, destinations):
    brier=1+sum(q*q for q in distribution.values())-2*distribution.get(target,0.)
    logloss=-math.log(.999*distribution.get(target,0.)+.001/64)
    adjacent=[]
    for d in destinations:
        p=sum(q for s,q in distribution.items() if chess.square_distance(d,s)==1)
        adjacent.append((p-int(chess.square_distance(d,target)==1))**2)
    return brier,logloss,mean(adjacent) if adjacent else None


def audit(plan,out):
    sealed=read(out/"sealed.json")
    exports=read(out/"export-hashes.json")
    assert sha(out/"model.json")==sealed["model"] and sha(out/"export-hashes.json")==sealed["inputs"]
    games=[]; selected=[]; count=Counter()
    for i,g in enumerate(plan["games"]):
        if g["split"]!="test":continue
        d=out/f"game-{i:03d}"
        assert sha(d/"labels.json")==exports[i]["labels"] and sha(d/"predictions.json")==sealed["predictions"][str(i)]
        labels=read(d/"labels.json")
        totals=defaultdict(lambda:defaultdict(list))
        counts=read(d/"counts.json")
        count.update(counts)
        for r in read(d/"predictions.json"):
            target=labels[str(r["ply"])]
            preds={k:{int(s):p for s,p in x.items()} for k,x in r["distributions"].items()}
            count["tested"]+=1;count["missingFromRoots"]+=target not in preds["raw"]
            cohort=["any"]
            if r["full"] and len(preds["raw"])>1: cohort.append("full")
            for name,q in preds.items():
                b,l,a=risks(q,target,r["destinations"])
                for cell in cohort:
                    totals[cell][name].append(b)
                totals["logLoss"][name].append(l)
                if a is not None: totals["adjacent"][name].append(a)
            if len(cohort)>1 or target not in preds["raw"]:
                selected.append(dict(index=i,source=g["source"],ply=r["ply"],target=target,full=r["full"],
                    roots=preds["raw"],learned=preds["learned"],tracker=preds["tracker"].get(target,0.),
                    gain=totals["any"]["raw"][-1]-totals["any"]["learned"][-1]))
        games.append(dict(index=i,opponent=g["opponent"],group=g["group"],rows={k:len(v["learned"]) for k,v in totals.items()},
                          means={k:{a:mean(z) for a,z in v.items()} for k,v in totals.items()}))
    def summarize(rows,cell):
        eligible=[r for r in rows if cell in r["means"]]
        if not eligible:return dict(games=0,turns=0,means={},effects={})
        means={arm:mean(g["means"][cell][arm] for g in eligible) for arm in eligible[0]["means"][cell]}
        bygroup=defaultdict(list)
        for g in eligible:bygroup[g["group"]].append(g["means"][cell])
        groups=list(bygroup.values())
        rng=np.random.default_rng(plan["seed"])
        sample=rng.integers(0,len(groups),size=(10000,len(groups)))
        sizes=np.array([len(z) for z in groups])
        effects={}
        for ctrl in ("raw","tracker","restricted","blend"):
            totals=np.array([sum(r[ctrl]-r["learned"] for r in z) for z in groups])
            intervals=np.quantile(totals[sample].sum(1)/sizes[sample].sum(1),[.025,.975]).tolist()
            effects[ctrl]=dict(gain=means[ctrl]-means["learned"],paired95=intervals)
        return dict(games=len(eligible),families=len(groups),turns=sum(r["rows"][cell] for r in eligible),means=means,effects=effects)
    main=summarize(games,"any");full=summarize(games,"full")
    byop={op:summarize([r for r in games if r["opponent"]==op],"any") for op in sorted({r["opponent"] for r in games})}
    passed=(all(main["effects"][c]["paired95"][0]>0 for c in ("raw","tracker")) and
            all(r["effects"]["raw"]["gain"]>0 for r in byop.values()) and
            full["games"]>0 and full["effects"]["raw"]["gain"]>0 and main["effects"]["blend"]["gain"]>0)
    examples=sorted(selected,key=lambda r:r["gain"])
    return dict(passed=bool(passed),counts=count,all=main,full=full,opponents=byop,
                logLoss=summarize(games,"logLoss"),adjacent=summarize(games,"adjacent"),games=games,
                examples=[*examples[:3],*examples[-3:]],seal=sha(out/"sealed.json"))
