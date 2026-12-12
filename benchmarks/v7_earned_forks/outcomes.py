"""Paired outcomes of the intended and changed actions, clustered at source opening."""
from collections import Counter,defaultdict
from random import Random

LABEL = {0:"L", .5:"D", 1:"W"}


def points(outcome, side):
    result=outcome["result"]
    assert result in ("1-0","0-1","1/2-1/2")
    if result=="1/2-1/2":
        return .5
    return float((result=="1-0")==(side=="white"))


def estimate(records,seed):
    transitions=Counter()
    blocks=defaultdict(list)
    scores=[0.,0.]
    for opening,left,right in records:
        transitions[LABEL[left]+" to "+LABEL[right]]+=1
        blocks[opening].append(right-left)
        scores[0]+=left
        scores[1]+=right
    grouped=[(sum(vals),len(vals)) for _,vals in sorted(blocks.items())]
    rng=Random(seed)
    boot=[]
    for _ in range(20000):
        sample=rng.choices(grouped,k=len(grouped))
        boot.append(sum(s for s,_ in sample)/sum(n for _,n in sample))
    boot.sort()
    return dict(pairs=len(records),original=scores[0],changed=scores[1],net=scores[1]-scores[0],
                averageGain=(scores[1]-scores[0])/len(records),interval=[boot[499],boot[19499]],transitions=dict(transitions))


def summarize(plan,rows):
    records=[];first=[];positions=[];forfeits=[]
    assert len(rows)==len(plan["cases"])==26
    indices={r["index"]:r for r in rows}
    assert set(indices)==set(range(26))
    for i,c in enumerate(plan["cases"]):
        row=indices[i]
        assert row["id"]==c["id"] and row["ply"]==c["ply"] and len(row["pairs"])==len(c["futureSeeds"])
        deltas=[];counts=Counter()
        for rep,arms in enumerate(row["pairs"]):
            p=[points(arms[k],c["side"]) for k in ("native","expert")]
            for k,r in arms.items():
                if r.get("failedSide"):
                    forfeits.append(dict(index=i,rep=rep,arm=k,outcome=r))
            item=(c["openingSeed"],*p)
            records.append(item)
            if rep==0:first.append(item)
            deltas.append(p[1]-p[0])
            counts[LABEL[p[0]]+" to "+LABEL[p[1]]]+=1
        positions.append(dict(index=i,id=c["id"],ply=c["ply"],original=c["native"],changed=c["expert"],
                              net=sum(deltas),transitions=counts))
    return dict(status="complete",games=len(records)*2,decisions=len(positions),sources=len({c["id"] for c in plan["cases"]}),
                openings=len({c["openingSeed"] for c in plan["cases"]}),firstStream=estimate(first,plan["bootstrapSeed"]),
                allStreams=estimate(records,plan["bootstrapSeed"]),positions=positions,forfeits=forfeits,
                decisionCounts=dict(better=sum(r["net"]>0 for r in positions),tied=sum(r["net"]==0 for r in positions),
                                    worse=sum(r["net"]<0 for r in positions)))
