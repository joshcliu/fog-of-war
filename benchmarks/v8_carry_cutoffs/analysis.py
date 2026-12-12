"""Shared opening-block draws for the factorial contrasts and prospective repeat."""
from collections import Counter
import random

TIMES=(4,16,0)
WIDTHS=(256,4096,16384,0)
SIDES=("white","black")
PHASES=("1-8","9-16","17+")


def name(seconds,roots,carry=True):
    return f"t{seconds or 'bank'}-r{roots or 'all'}-{'carry' if carry else 'discard'}"


ANCHOR=name(0,0)
ABLATIONS=((16,4096),(0,0))


def cell_map():
    result={name(t,k):dict(seconds=t,roots=k,carry=True) for t in TIMES for k in WIDTHS}
    for t,k in ABLATIONS:
        result[name(t,k,False)]=dict(seconds=t,roots=k,carry=False)
    return result


def summarize(plan,specs,rows,stage):
    modes=sorted({s["mode"] for s in specs})
    expected={s["id"]:s for s in specs}
    cells={(r["seed"],r["color"],r["mode"]):r for r in rows}
    assert len(cells)==len(expected)==len(rows)==200*len(modes)
    assert all(all(r[k]==v for k,v in expected[r["id"]].items()) for r in rows)
    seeds=sorted({r["seed"] for r in rows})
    first=modes[0]
    strata=[[i for i,s in enumerate(seeds) if bool(cells[s,"white",first]["opening"])==forced] for forced in (False,True)]
    assert list(map(len,strata))==[50,50]
    for s in seeds:
        ref=cells[s,"white",first]
        for c in SIDES:
            for m in modes:
                r=cells[s,c,m]
                assert all(ref[k]==r[k] for k in ("opening","whiteSeed","blackSeed","opponent")) and r["opponent"]=="v7"
    scores,series={},{}
    for m in modes:
        group=[r for r in rows if r["mode"]==m]
        pts=[r["points"] for r in group]
        totals={}
        for phase in PHASES:
            a=Counter()
            for r in group:a.update(r["openingAudit"][phase])
            totals[phase]=dict(a)
        low={}
        for threshold in (5,10,30):
            subset=[r for r in group if r["minBank"] is not None and r["minBank"]<threshold]
            low[threshold]=dict(games=len(subset),points=sum(r["points"] for r in subset))
        scores[m]=dict(points=sum(pts),games=len(pts),wdl=[pts.count(v) for v in (1,.5,0)],
            colors={c:sum(r["points"] for r in group if r["color"]==c) for c in SIDES},
            byStart={k:sum(r["points"] for r in group if bool(r["opening"])==bool(i)) for i,k in enumerate(("natural","fourPly"))},
            forfeits=[(r["id"],r["forfeit"],r["reason"]) for r in group if r["forfeit"]],lowBank=low,phases=totals)
        series[m]=[sum(cells[s,c,m]["points"] for c in SIDES)/2 for s in seeds]

    contrasts={}
    def linear(label,terms):
        contrasts[label]=[sum(weight*series[m][i] for weight,m in terms) for i in range(len(seeds))]
    for m in modes:
        if m!=ANCHOR:linear(m+" minus anchor",[(1,m),(-1,ANCHOR)])
    if stage=="match":
        for lo,hi in zip(TIMES,TIMES[1:]):
            linear(f"time {hi} minus {lo}",[(sgn/len(WIDTHS),name(t,k)) for t,sgn in ((hi,1),(lo,-1)) for k in WIDTHS])
        for lo,hi in zip(WIDTHS,WIDTHS[1:]):
            linear(f"roots {hi} minus {lo}",[(sgn/len(TIMES),name(t,k)) for k,sgn in ((hi,1),(lo,-1)) for t in TIMES])
        linear("time by root interaction",[(1,name(0,0)),(-1,name(4,0)),(-1,name(0,256)),(1,name(4,256))])
        for t,k in ABLATIONS:
            linear(name(t,k)+" minus discard",[(1,name(t,k)),(-1,name(t,k,False))])

    # Reusing the RNG seed gives every comparison exactly the same stratified draws.
    # Build frequencies once. NumPy is optional on the coordinator's interpreter.
    rng=random.Random(plan["bootstrapSeed"]+int(stage=="confirmation"))
    draws=20000
    try:
        import numpy as np
    except ImportError:
        np=None
    data=series|contrasts
    keys=list(data)
    if np is not None:
        weights=np.empty((draws,len(seeds)),dtype=np.float64)
        for i in range(draws):
            block=rng.choices(strata[0],k=50)+rng.choices(strata[1],k=50)
            weights[i]=np.bincount(block,minlength=len(seeds))
        estimates=weights @ np.asarray([data[k] for k in keys]).T/len(seeds)
        estimates.sort(axis=0)
        ordered={k:estimates[:,i] for i,k in enumerate(keys)}
    else:
        # Integer score halves and precomputed draw indices keep this path dependency-free.
        blocks=[rng.choices(strata[0],k=50)+rng.choices(strata[1],k=50) for _ in range(draws)]
        ordered={k:sorted(sum(v[i] for i in block)/len(seeds) for block in blocks) for k,v in data.items()}
    def stats(key):
        v=ordered[key]
        return dict(mean=sum(data[key])/len(seeds),paired95=[float(v[499]),float(v[19499])],
                    selectionLower=float(v[int(draws*.05/11)-1]))
    for m in modes:scores[m]["paired95"]=stats(m)["paired95"]
    delta={k:stats(k) for k in contrasts}
    clear=not any(r["forfeit"] for r in rows)
    eligible=[]
    for m in modes:
        if m==ANCHOR or not plan["cells"][m]["carry"]:continue
        cell=plan["cells"][m];score=scores[m];d=delta[m+" minus anchor"]
        used=Counter()
        for phase in score["phases"].values():used.update(phase)
        active=((not cell["seconds"] or used["fixedTimeStop"]>0) and (not cell["roots"] or used["rootStops"]>0)
                and used["reusedActual"]>0)
        if (clear and active and score["points"]>=120 and score["paired95"][0]>.5 and
            (d["selectionLower"] if stage=="match" else d["paired95"][0])>0):
            eligible.append(m)
    winner=sorted(eligible,key=lambda m:(-scores[m]["points"],m))[0] if eligible else None
    return dict(stage=stage,arms=scores,contrasts=delta,forfeitFree=clear,nominee=winner)
