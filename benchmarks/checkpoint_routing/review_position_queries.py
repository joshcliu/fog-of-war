"""Independently reconcile each proposed move with its private input, sample and recorded search."""
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.submission_composition.study import read,save,sha


def review(path):
    p=read(path)
    root=ROOT/p["output"]
    assert p==read(root/"protocol.json")
    gate=read(root/"proposal-review.json")
    selected=read(root/"disagreements.json")
    max_cases=read(ROOT/p["design"])["maximumDisagreementsPerSplit"]
    matches=Counter()
    eligible_by_split=Counter()
    chosen=set()
    sources=Counter()
    overlap=[]
    latencies=[]
    examples=[]
    for c in p["cases"].values():
        parent=root/f"query-{c['index']:03d}"
        choices=read(parent/"decisions.json")
        assert read(parent/"execution/execution.json")["returncode"]==0
        private=read(ROOT/p["discovery"]/c["id"]/(c["side"]+"-private.json"))
        inputs={k:private[k] for k in ("observations","ownMoves")}
        rebuilt={}
        for label in ("live","tactical"):
            for rep in (0,1):
                k=f"{label}-{rep}"
                folder=parent/k
                cmd=read(folder/"command.json")
                assert cmd[cmd.index("--payload")+1].endswith("/"+p["proposers"][label])
                assert int(cmd[cmd.index("--seed")+1])==p["seedBase"]+64*c["index"]+2*rep
                (init,start),(req,state),(turn,reply),(end,closed)=list(viewrpc(folder))
                assert init=={"side":c["side"]} and start["ready"]
                assert req==dict(op="restore",seconds=120.,**inputs) and state["transcriptSha256"]==digest(inputs)
                assert state["complete"] and state["endpoint"]==state["ply"]==c["ply"]
                assert state["legal"]==reply["legal"]==c["legal"]
                assert state["observation"]==reply["observation"]==inputs["observations"][-1]
                assert turn==dict(op="play",clock=private["clock"],increment=2.,iterations=None)
                assert end=={"op":"close"} and closed["closed"] and read(folder/"exit.json")["returncode"]==0
                r=reply["row"]
                z=choices[k]
                assert r["move"]==reply["move"]==z["move"] and r["move"] in c["legal"]
                assert all(z[f]==r[f] for f in ("source","error","iterations","roots"))
                assert z["worlds"]==r["currentWorlds"] and z["receipt"]==[state["digest"],state["worlds"],digest(state["updates"])]
                assert ("tacticalFrontier" in r)==(label=="tactical") and z["redirects"]==r.get("tacticalFrontier",{}).get("replaced",0)
                assert 0<=z["elapsed"]<private["clock"] and z["elapsed"]<=r["budgetSeconds"]+.35
                rebuilt[label,rep]=z
                sources[r["source"]]+=1
                latencies.append(z["elapsed"])
        for rep in (0,1):
            a,b=(rebuilt[label,rep] for label in ("live","tactical"))
            assert a["receipt"]==b["receipt"]
            if a["source"]==b["source"]=="search" and min(a["worlds"],b["worlds"])>0 and len(c["legal"])>1:
                ca,cb=Counter(a["roots"]),Counter(b["roots"])
                denom=(ca|cb).total()
                if denom:overlap.append((ca&cb).total()/denom)
                matches["sameSeedSearchComparisons"]+=1
                matches["sameSeedDifferentMoves"]+=a["move"]!=b["move"]
                matches["sameSeedSameRootMultiset"]+=ca==cb
        live,tac=rebuilt["live",0],rebuilt["tactical",0]
        if live["source"]==tac["source"]=="search" and min(live["worlds"],tac["worlds"])>0 and len(c["legal"])>1 and live["move"]!=tac["move"]:
            eligible_by_split[c["split"]]+=1
            if eligible_by_split[c["split"]]<=max_cases:
                chosen.add(str(c["index"]))
                s=selected[str(c["index"])]
                assert s["actions"]==[live["move"],tac["move"]] and s["rootSeconds"]==max(live["elapsed"],tac["elapsed"])
                examples.append(dict(index=c["index"],split=c["split"],source=c["sourceFolder"],side=c["side"],ply=c["ply"],
                    view=inputs["observations"][-1],legal=c["legal"],actions=s["actions"],movesAtSecondSeed=[rebuilt[label,1]["move"] for label in ("live","tactical")],tacticalRedirects=tac["redirects"]))
        for label in ("live","tactical"):
            a,b=rebuilt[label,0],rebuilt[label,1]
            if a["source"]==b["source"]=="search" and min(a["worlds"],b["worlds"])>0 and len(c["legal"])>1:
                matches[label+"AcrossSeedSearchComparisons"]+=1
                matches[label+"AcrossSeedDifferentMoves"]+=a["move"]!=b["move"]
    assert dict(eligible_by_split)==gate["available"] and set(selected)==chosen and len(latencies)==gate["queries"]
    result=dict(queries=len(latencies),positions=len(p["cases"]),sourceCounts=sources,comparisons=matches,
                medianRootMultisetJaccard=median(overlap) if overlap else None,medianElapsed=median(latencies),
                minElapsed=min(latencies),maxElapsed=max(latencies),supply=eligible_by_split,selected=len(chosen),
                examples=examples,plan=sha(path),reviewSource=sha(Path(__file__)))
    target=root/"independent-query-review.json"
    if target.exists():assert result==read(target)
    else:save(target,result)
    print(json.dumps({k:v for k,v in result.items() if k!="examples"}))


if __name__=="__main__":
    with compute_slot("verify the matched private inputs and every checkpoint proposal"):
        review(Path(sys.argv[1]))
