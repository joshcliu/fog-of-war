"""Compare fixed-width belief proposals on private census histograms before revealing targets."""
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean
import math
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.conditional_king.policy import Reader,predict
from benchmarks.king_posterior.build import RATES
from benchmarks.submission_composition.study import read,save,sha


def fill(capacity, mass, amount):
    if amount==sum(capacity):
        return list(map(float,capacity))
    result=[0.]*len(mass)
    remaining={i for i,v in enumerate(capacity) if v}
    while amount>0:
        total=sum(mass[i] for i in remaining)
        factor=amount/total
        bound=[i for i in remaining if capacity[i]<=factor*mass[i]]
        if not bound:
            for i in remaining:result[i]=mass[i]*factor
            break
        for i in bound:
            result[i]=capacity[i]
            amount-=capacity[i]
            remaining.remove(i)
    return result


def forecast(counts, mass, candidate):
    """First/second moments of the resulting forecast and inclusion over all offsets."""
    squares=sorted(counts)
    cap=[counts[s] for s in squares]
    n=sum(cap); k=min(32,n); m=len(cap)
    if candidate:
        base=[1 if m<=k else 0]*m
        extra=fill([c-b if m<=k else 1 for c,b in zip(cap,base)],mass,k-sum(base))
        quotas=[b+x for b,x in zip(base,extra)]
    else:
        quotas=[k*c/n for c in cap]
    assert math.isclose(sum(quotas),k) and all(0<=q<=c+1e-10 for q,c in zip(quotas,cap))
    cumulative=np.r_[0.,np.cumsum(quotas)]
    cumulative[-1]=k
    # Crossing a cumulative boundary changes which stratum receives one extra representative.
    breaks=sorted({0.,1.,*(float(x%1.) for x in cumulative)})
    avg=np.zeros(m); support=np.zeros(m); norm=0.
    for lo,hi in zip(breaks[:-1],breaks[1:]):
        if hi-lo<1e-12:continue
        offset=(lo+hi)/2
        draws=np.diff(np.ceil(cumulative-offset)).astype(int)
        assert draws.sum()==k and all(0<=v<=c for v,c in zip(draws,cap))
        used=draws>0
        if candidate:
            probs=np.asarray(mass)*used
            probs/=probs.sum()
        else:
            probs=draws/k
        weight=hi-lo
        avg+=weight*probs
        support+=weight*used
        norm+=weight*float(probs@probs)
    assert math.isclose(sum(avg),1.)
    return dict(mean=dict(zip(squares,avg)),include=dict(zip(squares,support)),squaredNorm=norm)


def fixed(squares,q):
    return dict(mean=dict(zip(squares,q)),include={s:1. for s in squares},squaredNorm=sum(p*p for p in q))


def cohort(design,training):
    parent={}
    def find(x):
        parent.setdefault(x,x)
        while parent[x]!=x:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    def link(a,b):
        a,b=find(a),find(b)
        parent[max(a,b)]=min(a,b)
    fits=[]
    for g in training:
        if g["split"]=="fit":
            a="seed:"+g["family"]
            link(a,"opening:"+g["opening"])
            fits.append(a)
    rows=[]
    for study in design["origins"]:
        base=ROOT/"results"/study
        for s in read(base/"protocol.json")["games"]:
            if s["stage"]!="population":continue
            folder=base/s["id"]/"game"
            assert read(folder/"audit.json")["passed"] and not read(folder/"summary.json")["failure"]
            replay=read(folder/"replay.json")
            prefix=" ".join(f["move"] for f in replay["frames"][1:17])
            a=f"seed:{s['opponent']}/{s['seed']}"
            link(a,"opening:"+sha256(prefix.encode()).hexdigest())
            rows.append(dict(folder=str(folder.relative_to(ROOT)),side=s["color"],origin=study,seedKey=a))
    blocked={find(a) for a in fits}
    for r in rows:r["family"]=find(r["seedKey"])
    kept=[r for r in rows if r["family"] not in blocked]
    return kept,[r for r in rows if r["family"] in blocked]


def private(game,rates,model):
    folder=ROOT/game["folder"];side=game["side"];white=side=="white"
    rows={r["ply"]:r for r in map(__import__("json").loads,(folder/"candidate.jsonl").read_text().splitlines())}
    reader=Reader(white,rates)
    data=[]
    seen=Counter()
    for e in read(folder/"replay.json")["protocol"]["events"]:
        if e["side"]!=side or e["direction"]!="input" or len(e["text"])!=64:continue
        reader.accept(e["text"])
        ply=e["ply"]
        if ply not in rows:continue
        seen["decisions"]+=1
        if reader.tracker.enemy in e["text"]:continue
        seen["hidden"]+=1
        row=rows[ply];census=row.get("privateKingCensus")
        if not row["roots"] or not census or not census.get("sampleSize",0):continue
        counts=Counter()
        for half in ("halfA","halfB"):
            counts.update({int(s):v for s,v in census[half].items()})
        assert sum(counts.values())==census["sampleSize"]<=1000
        small=Counter(FowBoard(f).king(not white) for f in row["roots"])
        broadrow=reader.features(counts); smallrow=reader.features(small)
        proposal=predict(broadrow,model)
        data.append(dict(ply=ply, size=sum(counts.values()),squares=len(counts),
            rules=dict(logged=fixed(smallrow["squares"],predict(smallrow,model)),
                       rawBalanced=forecast(counts,broadrow["raw"],False),
                       candidate=forecast(counts,proposal,True), unrestricted=fixed(broadrow["squares"],proposal))))
    return data,dict(seen)


def score(path):
    plan=read(path); modelpath=ROOT/"results"/plan["previous"]/"model.json"
    model=read(modelpath);rates=read(ROOT/RATES)["rates"]
    output=ROOT/"results"/plan["id"];output.mkdir(exist_ok=False)
    old=read(ROOT/"benchmarks/plans"/(plan["previous"]+".json"))
    games,excluded=cohort(plan,old["games"])
    save(output/"cohort.json",dict(games=games,excluded=excluded,model=sha(modelpath),design=sha(path)))
    hashes=[]
    for i,g in enumerate(games):
        data,counts=private(g,rates,model)
        f=output/f"forecast-{i:03d}.json"
        save(f,dict(rows=data,counts=counts));hashes.append(sha(f))
    save(output/"forecasts-sealed.json",hashes)
    scored=[];missing=Counter(); coverage=[]
    for i,g in enumerate(games):
        f=output/f"forecast-{i:03d}.json"
        assert sha(f)==hashes[i]
        private_rows=read(f)
        rows={r["ply"]:r for r in private_rows["rows"]}
        missing.update(private_rows["counts"]); missing["scored"]+=len(rows)
        b=FowBoard();cells=defaultdict(list); hits=defaultdict(list)
        for frame in read(ROOT/g["folder"]/"replay.json")["frames"]:
            if frame["ply"]:b.push_uci(frame["move"])
            if frame["ply"] not in rows:continue
            r=rows[frame["ply"]];s=str(b.king(g["side"]!="white"))
            assert frame[g["side"]][int(s)]=="?"
            for arm,v in r["rules"].items():
                cells[arm].append(1+v["squaredNorm"]-2*v["mean"].get(s,0))
                hits[arm].append(v["include"].get(s,0))
            if s not in r["rules"]["logged"]["mean"]:
                coverage.append(r["rules"]["candidate"]["include"].get(s,0))
        assert len(cells["candidate"])==len(rows)>0
        scored.append(dict(**g,turns=len(rows),brier={k:mean(v) for k,v in cells.items()},
                           inclusion={k:mean(v) for k,v in hits.items()}))
    effects={}
    families=sorted({g["family"] for g in scored})
    groups=[[g for g in scored if g["family"]==f] for f in families]
    draws=np.random.default_rng(461117701).integers(0,len(groups),(10000,len(groups)))
    sizes=np.asarray([len(z) for z in groups])
    for ctrl in ("logged","rawBalanced"):
        ds=np.asarray([sum(g["brier"][ctrl]-g["brier"]["candidate"] for g in grp) for grp in groups])
        effects[ctrl]=dict(gain=float(ds.sum()/len(scored)),paired95=np.quantile(ds[draws].sum(1)/sizes[draws].sum(1),[.025,.975]).tolist())
    def means(key,subset):
        return {a:mean(r[key][a] for r in subset) for a in subset[0][key]}
    panels={k:means("brier",[g for g in scored if g["origin"]==k]) for k in plan["origins"]}
    hits=means("inclusion",scored)
    passed=bool(len(groups)>=6 and all(e["paired95"][0]>0 for e in effects.values()) and
                hits["candidate"]>hits["logged"] and all(c["candidate"]<c["logged"] for c in panels.values()))
    result=dict(games=len(scored),excluded=len(excluded),families=len(groups),counts=missing,brier=means("brier",scored),
                inclusion=hits,originalMisses=len(coverage),candidateHitOnOriginalMiss=mean(coverage) if coverage else None,
                effects=effects,panels=panels,passed=passed,records=scored)
    save(output/"review.json",result)
    print({k:v for k,v in result.items() if k!="records"})


if __name__=="__main__":
    with compute_slot("study 32-root king support using existing private census samples"):
        score(Path(__file__).with_name("design.json"))
