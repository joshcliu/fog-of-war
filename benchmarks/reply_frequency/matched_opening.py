"""Find supported opening alternatives using outcomes within fixed, colored bot matchups."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.reply_frequency.study import digest
from referee import FowBoard, fow_moves, observation

PLAN=ROOT/"benchmarks/plans/local-matched-opening-returns-2026-11-14-v1.json"


def entries(plan):
    catalog={}
    for name,pin in plan["inputs"].items():
        assert sha(ROOT/name)==pin
        m=read(ROOT/name)
        assert m["bothTop20"] and m["publicOnly"] and m["activeVersionsOnly"]
        for g in m["games"]:
            if g["id"] in catalog:
                assert catalog[g["id"]]["sha256"]==g["sha256"]
            catalog[g["id"]]=g
    groups={"train":[],"test":[]}
    seen=set()
    exclusions=Counter()
    for _,g in sorted(catalog.items()):
        path=ROOT/g["path"]
        assert sha(path)==g["sha256"]
        game=read(path)
        if game["reason"] not in ("Threefold repetition","King capturable") or game["result"] not in ("1-0","0-1","1/2-1/2"):
            exclusions[game["reason"]]+=1
            continue
        assert game["timeControl"]=={"baseSeconds":180,"incrementSeconds":2} and game["rulesVersion"]=="fow-v1"
        h=digest([r["move"] for r in game["frames"][1:]])
        if h in seen:
            exclusions["duplicate trajectory"]+=1
            continue
        seen.add(h)
        pair=sorted([game["whitePlayerId"],game["blackPlayerId"]])
        split="test" if int(digest(["119203153",*pair]),16)%4==0 else "train"
        groups[split].append(g["path"])
    return groups,exclusions


def collect(paths):
    table=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    versions={}
    for name in paths:
        game=read(ROOT/name)
        frames=game["frames"]; pos=FowBoard(); own=[[],[]]; views=[[],[]]
        for ply,(f,nxt) in enumerate(zip(frames[:8],frames[1:9])):
            seat=ply%2
            for j,side in enumerate(("white","black")):
                views[j].append(f[side])
            who,opp=("white","black") if not seat else ("black","white")
            assert f[who]==observation(pos,pos.turn)
            uci=nxt["move"]
            assert uci in {m.uci() for m in fow_moves(pos)}
            if ply>=2:
                h=digest([who,*views[seat],*own[seat]])
                stratum=tuple(str(game[s+k]) for s in (who,opp) for k in ("PlayerId","Version"))
                pts=.5 if game["result"]=="1/2-1/2" else float(game["result"]==("0-1" if seat else "1-0"))
                table[h][stratum][uci].append(pts)
                versions[h]=(who,ply)
            pos.push_uci(uci);own[seat].append(uci)
    return table,versions


def differences(arms,base,alt):
    return {s:(fmean(m[alt])-fmean(m[base]),len(m[alt]),len(m[base]))
            for s,m in arms.items() if base in m and alt in m}


def propose(train,contexts):
    chosen={}
    inspected=0; supported=0
    for h,arms in train.items():
        freq=Counter()
        for moves in arms.values():
            freq.update({a:len(v) for a,v in moves.items()})
        base=min(freq,key=lambda a:(-freq[a],a))
        candidates=[]
        for a in freq.keys()-{base}:
            inspected+=1
            delta=differences(arms,base,a)
            if len(delta)<3 or len({k[0] for k in delta})<2 or len({k[2] for k in delta})<2:
                continue
            supported+=1
            # Equal vote per observed stratum; two zero-difference pseudo-strata.
            gain=sum(d[0] for d in delta.values())/(2+len(delta))
            if gain>=.1:
                candidates.append((-gain,-len(delta),a))
        if candidates:
            neg,n,a=min(candidates)
            chosen[h]=dict(baseline=base,alternative=a,side=contexts[h][0],ply=contexts[h][1],
                           trainingGain=-neg,trainingStrata=-n)
    return chosen,dict(privateHistories=len(train),alternativePairs=inspected,pairsWithOverlap=supported)


def run():
    p=read(PLAN)
    assert sha(Path(__file__))==p["code"]
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    groups,excluded=entries(p)
    train,contexts=collect(groups["train"])
    table,supply=propose(train,contexts)
    save(out/"locked-table.json",table)
    test,_=collect(groups["test"])
    paired=defaultdict(list); audited=[]
    for h,rule in table.items():
        arms=test.get(h,{})
        for s,(d,na,nb) in differences(arms,rule["baseline"],rule["alternative"]).items():
            key=digest(sorted([s[0],s[2]]))
            paired[key].append(d)
            audited.append(dict(history=h,teamPair=key,delta=d,nAlternative=na,nBaseline=nb))
    means=[fmean(vals) for _,vals in sorted(paired.items())]
    lo=hi=None
    if means:
        rng=random.Random(119203154)
        boot=sorted(fmean(rng.choices(means,k=len(means))) for _ in range(4000))
        lo,hi=boot[99],boot[3900]
    passed=(len({v["history"] for v in audited})>=2 and len(paired)>=3 and lo is not None and lo>0)
    save(out/"comparison.json",audited)
    result=dict(games={k:len(v) for k,v in groups.items()},excluded=excluded,train=supply,lockedRules=len(table),
                heldoutMatchedStrata=len(audited),heldoutUniqueHistories=len({v["history"] for v in audited}),
                heldoutTeamPairs=len(paired),scoreDifference=fmean(means) if means else None,interval=[lo,hi],
                passed=passed,tableSha=sha(out/"locked-table.json"),causalEstimate=False)
    save(out/"result.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("test matched private-opening returns on disjoint opponent matchups"):
        run()
