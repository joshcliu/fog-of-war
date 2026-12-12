"""Seal search decisions before scoring them against archived independent native returns."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.full_menu_search.rollout_player import load_actor,seed
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import Returns
from research.terminal_plan_player import load
from research.terminal_plan_search import continuation,proposal_probabilities


def run_case(args):
    p,c,record=args
    encoder=Player(ROOT/p["encoder"]);value=Returns(ROOT/p["returns"])
    weights={k:load(ROOT/p[k]) for k in ("imitation","reward")}
    file=ROOT/p["reference"]/"cases"/c["id"]/str(record["seed"])/"private-rpc.jsonl"
    with file.open() as stream:
        hello,_,private,restored=[json.loads(next(stream))["value"] for _ in range(4)]
    own=load_actor(hello["side"]=="white",private)
    assert restored["observation"]==own.tracker.current and restored["complete"] and c["ply"]==own.ply
    moves=sorted(own.tracker.legal_moves(),key=lambda m:m.uci())
    assert [m.uci() for m in moves]==sorted(restored["legal"])
    native=record["move"];assert native==c["policy"]["native"]
    proposals=sorted({native,c["policy"]["one"]})
    assert set(proposals)<=set(restored["legal"])
    indices=read(ROOT/p["worlds"]/"cases"/(c["id"]+".json"))["samples"]
    rows=[];choices={"native":native};t=time.monotonic()
    for mode,w in weights.items():
        direct=proposal_probabilities(own,moves,encoder,w)
        choices[mode+"Direct"]=min(proposals,key=lambda a:(-direct[a],a!=native,a))
        if len(proposals)==1:
            choices[mode+"Search"]=native
            continue
        points=Counter()
        for index in indices:
            for defender in ("imitation","factored"):
                seeds=[seed(p["seed"],c["id"],index,defender,i) for i in range(2)]
                for move in proposals:
                    r,n,end=continuation(record["roots"][index],own,move,defender,encoder,value,w,weights["imitation"],seeds,p["horizon"])
                    rows.append(dict(mode=mode,index=index,defender=defender,move=move,score=r,plies=n,end=end))
                    points[move]+=r
        choices[mode+"Search"]=min(proposals,key=lambda a:(-points[a],a!=native,a))
    return dict(id=c["id"],choices=choices,worlds=indices,paths=rows,seconds=time.monotonic()-t)


def main(path):
    p=read(path)
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    for name,digest in p["hashes"].items():assert sha(ROOT/name)==digest,name
    hist=read(ROOT/p["historyStudy"])
    roots=read(ROOT/p["reference"]/"choices.json")
    args=[(p,{k:c[k] for k in ("id","ply","policy")},roots[c["id"]][0]) for c in hist["cases"].values()]
    sealed={}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for row in pool.map(run_case,args,chunksize=1):
            f=out/"cases"/(row["id"]+".json");save(f,row);sealed[row["id"]]=sha(f)
    save(out/"seal.json",sealed)
    outcomes=defaultdict(dict)
    for j in hist["jobs"]:
        row=read(ROOT/hist["output"]/f"branch-{j['index']:04d}"/"result.json")
        assert row["job"]==j and row["status"]=="complete"
        c=hist["cases"][str(j["parent"])]
        action=c["actions"][j["action"]]
        value=.5 if row["result"]=="1/2-1/2" else float((row["result"]=="1-0")==(c["side"]=="white"))
        outcomes[c["id"],j["opponent"],action][j["repeat"]]=value
    results={}
    paths=Counter();by_case=[]
    for c in hist["cases"].values():
        f=out/"cases"/(c["id"]+".json");assert sha(f)==sealed[c["id"]]
        r=read(f)
        for t in r["paths"]:
            paths[t["end"]]+=1
            paths["simulatedPlies"]+=t["plies"]
        by_case.append(dict(id=c["id"],group=c["originSeed"],choices=r["choices"],outcomes={}))
        for opp in hist["opponents"]:
            d={}
            for mode,a in r["choices"].items():
                samples=outcomes[c["id"],opp,a]
                assert sorted(samples)==[0,1]
                d[mode]=sum(samples.values())
            by_case[-1]["outcomes"][opp]=d
    assert len({r["group"] for r in by_case})==len(by_case)
    passed=True
    for opp in hist["opponents"]:
        cells=[r["outcomes"][opp] for r in by_case]
        totals={k:sum(c[k] for c in cells) for k in cells[0]}
        comparisons={}
        for k in ("rewardDirect","native","imitationSearch"):
            diff=np.asarray([(c["rewardSearch"]-c[k])/2 for c in cells])
            rng=np.random.default_rng(p["seed"])
            boot=diff[rng.integers(len(diff),size=(10000,len(diff)))].mean(1)
            comparisons[k]=dict(delta=float(diff.mean()),paired95=np.quantile(boot,[.025,.975]).tolist())
            passed &= diff.mean()>0
        results[opp]=dict(points=totals,comparisons=comparisons,denominator=2*len(cells))
    changed=sum(r["choices"]["rewardSearch"]!=r["choices"]["native"] for r in by_case)
    save(out/"paired-choices.json",by_case)
    save(out/"review.json",dict(counts=dict(paths),nativePositions=len(by_case),changedFromNative=changed,
                                panels=results,retrospective=True,earnsFreshTest=bool(passed and changed>=4)))


if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--plan",required=True,type=Path)
    with compute_slot("search on native belief samples with terminal-trained private policies"):
        main(a.parse_args().plan)
