"""Opening-seed paired contrasts for stock versus T2 on two RC settings."""
from collections import Counter
from random import Random
from statistics import mean, median

ARMS = ("R12stock", "R13stock", "R12T2", "T2")
CONTRASTS = {
    "T2_minus_stock": (-.5,-.5,.5,.5),
    "RC13_minus_RC12": (-.5,.5,-.5,.5),
    "clock_on_RC12": (-1,0,1,0), "clock_on_RC13": (0,-1,0,1),
    "credit_on_stock": (-1,1,0,0), "credit_on_T2": (0,0,-1,1),
    "interaction": (1,-1,-1,1),
}
PRIMARY = ("T2_minus_stock", "RC13_minus_RC12")


def contrast(values, weights):
    return sum(x*y for x,y in zip(values,weights))


def estimate(point, draws, alpha):
    draws = sorted(draws)
    return dict(effect=point, interval=[draws[int(alpha/2*len(draws))], draws[int((1-alpha/2)*len(draws))-1]])


def grade(rows, panels, draws=20000):
    index = {(r["panel"],r["pair"],r["color"],r["arm"]):r for r in rows}
    wanted = {(op,p,c,arm) for op,s in panels.items() for p in range(s["pairs"])
              for c in ("white","black") for arm in ARMS}
    if len(index)!=len(rows) or index.keys()!=wanted or any(r["infra"] for r in rows):
        raise ValueError("Incomplete, duplicate, or infra field result")
    rng=Random(2760909)
    reports={}
    pooled={k:[0.]*draws for k in PRIMARY}
    effects={k:0. for k in PRIMARY}
    for op,s in panels.items():
        pairs=[[mean(index[op,p,c,arm]["points"] for c in ("white","black")) for arm in ARMS]
               for p in range(s["pairs"])]
        means=[mean(col) for col in zip(*pairs)]
        samples=[[] for _ in ARMS]
        for _ in range(draws):
            for dest,col in zip(samples,zip(*rng.choices(pairs,k=len(pairs)))):
                dest.append(sum(col)/len(pairs))
        stats={}
        for label,weights in CONTRASTS.items():
            point=contrast(means,weights)
            dist=[contrast(v,weights) for v in zip(*samples)]
            stats[label]=estimate(point,dist,.05)
            if label in PRIMARY:
                effects[label]+=s["weight"]*point
                pooled[label]=[a+s["weight"]*b for a,b in zip(pooled[label],dist)]
        cells={}
        for arm in ARMS:
            rr=[r for r in rows if r["arm"]==arm and r["panel"]==op]
            counts=Counter(r["points"] for r in rr)
            speeds=[r["opponentIterationsPerSecond"] for r in rr if r.get("opponentIterationsPerSecond") is not None]
            cells[arm]=dict(games=len(rr),points=sum(r["points"] for r in rr),wins=counts[1],draws=counts[.5],losses=counts[0],
                byColor={c:sum(r["points"] for r in rr if r["color"]==c) for c in ("white","black")},
                forfeits=sum(r["failedSide"] is not None for r in rr),minFinalBank=min(r["candidateClock"] for r in rr),
                medianOpponentIterationsPerSecond=median(speeds) if speeds else None,opponentThroughputGames=len(speeds))
        reports[op]=dict(arms=cells,exploratory95=stats)
    main={k:estimate(effects[k],pooled[k],.025) for k in PRIMARY}
    for value in main.values():
        effect=value["effect"];lo,hi=value["interval"]
        value["decision"]=("positive effect supported" if effect>=.02 and lo>0 else
            "negative effect supported" if effect<=-.02 and hi<0 else "unresolved")
    return dict(primaryAdjusted97_5=main,panels=reports,uniqueGames=len(rows),
        cleanClocksAndForfeits=all(r["failedSide"] is None and r["candidateClock"]>=10 for r in rows))


def self_test():
    p={"v10":{"pairs":2,"weight":.5},"v9":{"pairs":2,"weight":.25},"v8":{"pairs":2,"weight":.25}}
    rows=[dict(panel=op,pair=n,color=c,arm=a,points=.5*int(a in ("T2","R12T2"))+.5*int(a in ("T2","R13stock")),
               candidateClock=30,infra=False,failedSide=None) for op in p for n in range(2) for c in ("white","black") for a in ARMS]
    r=grade(rows,p,200)
    if any(v["effect"]!=.5 or v["interval"]!=[.5,.5] for v in r["primaryAdjusted97_5"].values()) or r["panels"]["v10"]["exploratory95"]["interaction"]["effect"]!=0:
        raise ValueError("Factorial grading fixture")
    for row in rows:row["points"]=.5
    if any(v["decision"]!="unresolved" for v in grade(rows,p,200)["primaryAdjusted97_5"].values()):
        raise ValueError("Null grading fixture")
