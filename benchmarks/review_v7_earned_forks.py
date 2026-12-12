"""Recount move-pair transitions from terminal replays and validate each archived fork boundary."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from v7_earned_forks.selection import PARENT, ROOT, digest, read
from v7_earned_forks.outcomes import LABEL, points, summarize


def frames(file):
    with gzip.open(file) as f:
        return json.load(f)


def close_clocks(x,y):
    return len(x)==len(y)==2 and all(abs(a-b)<1e-5 for a,b in zip(x,y))


def review(out):
    p=read(out/"protocol.json")
    r=read(out/"result.json")
    assert r["status"]=="complete" and p==read(ROOT/"benchmarks/plans"/(out.name+".json"))
    for label,pin in read(out/"build.json").items():
        assert digest(out/label/"brain")==pin["binary"]
    rows=[];seeds=set();details=[];examples={};families={}
    for i,c in enumerate(p["cases"]):
        folder=out/"forks"/str(i)
        original=frames(PARENT/"match"/c["id"]/"replay.json.gz")["frames"]
        prefix=original[:c["ply"]+1]
        ep=read(folder/"endpoint.json")
        assert ep["preDecisionClocks"]==prefix[-1]["clocks"] and ep["postDecisionClocks"]==c["postDecisionClocks"]
        with gzip.open(PARENT/"match"/c["id"]/(c["side"]+".jsonl.gz")) as f:
            focal=next(t for t in map(json.loads,f) if t["decision"]==1+c["ply"]//2)
        assert focal["earnedIntended"]==c["native"] and focal["move"]==c["expert"]
        assert ep["account"]==dict(credit=focal["earnedCreditTotal"],debit=focal["earnedDebitTotal"])
        assert ep["reconstructed"][-1]["positions"]==focal["positions"]
        pairs=[];scores=[0.,0.];trans=[]
        for rep,seed in enumerate(c["futureSeeds"]):
            pair=read(folder/f"pair-{rep}.json");assert pair["seed"]==seed and seed not in seeds
            seeds.add(seed)
            outcomes={};numbers=[]
            for k,label in enumerate(("native","expert")):
                b=pair["arms"][label]
                replay=frames(folder/f"r{rep}-{label}.json.gz")
                fs=replay["frames"];assert fs[:len(prefix)]==prefix
                assert fs[len(prefix)]["move"]==c[label] and close_clocks(fs[len(prefix)]["clocks"],c["postDecisionClocks"])
                assert replay["outcome"]==b["outcome"] and close_clocks(b["postDecisionClocks"],c["postDecisionClocks"])
                outcomes[label]=b["outcome"]
                v=points(b["outcome"],c["side"]);numbers.append(v);scores[k]+=v
            a,b=pair["arms"]["native"],pair["arms"]["expert"]
            assert a["probes"]==b["probes"] and all(x["workers"]==y["workers"] and x["seq"]==y["seq"]
                  for x,y in zip(a["snapshot"],b["snapshot"],strict=True))
            event=LABEL[numbers[0]]+"/"+LABEL[numbers[1]]
            if numbers[0]!=numbers[1] and event not in examples:
                examples[event]=dict(index=i,source=c["id"],ply=c["ply"],side=c["side"],old=c["native"],
                                     new=c["expert"],stream=rep,clocks=c["postDecisionClocks"])
            trans.append(event);pairs.append(outcomes)
        rows.append(dict(index=i,id=c["id"],ply=c["ply"],pairs=pairs))
        details.append(dict(index=i,source=c["id"],color=c["side"],moveNumber=1+c["ply"]//2,original=c["native"],
            changed=c["expert"],originalPoints=scores[0],changedPoints=scores[1],firstStream=trans[0],
            allTransitions=trans,changedToComparedAlternative=c["expert"]==c["compared"]))
        families.setdefault(c["id"],[]).append(scores[1]-scores[0])
    assert summarize(p,rows)==r
    return dict(terminalReplays=2*len(seeds),positions=details,examples=examples,
        positionsWithBothWinLossDirections=sum("W/L" in t["allTransitions"] and "L/W" in t["allTransitions"] for t in details),
        independentOpeningBlocks=len({c["openingSeed"] for c in p["cases"]}))


if __name__=="__main__":
    dest=Path(sys.argv[2])
    doc=review(Path(sys.argv[1]))
    if dest.exists():assert read(dest)==doc
    else:
        with dest.open("x") as f:json.dump(doc,f,indent=2);f.write("\n")
