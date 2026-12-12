"""Measure the second move of an expert plan at an identical private board history."""
from collections import Counter
import argparse
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search import startup_admission
from benchmarks.continuation_value import worker_v3
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.full_belief.twin_remainder import one_start
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.contextual_search.fork_origins import packets
from referee import fow_moves


def register():
    design=Path(__file__).with_name("elite_followthrough_design.json")
    d=read(design);folder=ROOT/d["origins"];source=read(ROOT/d["source"])
    inventory=read(folder/"review.json")
    assert inventory["passed"] and inventory["design"]==sha(design)
    p={k:source[k] for k in ("python","nativePython","payload","rosterPlan","maxSuffixPlies","branchWallSeconds","opponents")}
    p.update(id=d["id"],output="results/"+d["id"],discovery=d["origins"],method=d,resources=d["resources"],
             cases=read(folder/"cases.json"),runner=str(Path(__file__).relative_to(ROOT)))
    current=read(ROOT/"benchmarks/plans/sketch5-displaced-policy-returns-2026-11-18-v1.json")
    h={k:v for k,v in current["hashes"].items() if k.startswith(("benchmarks/","scripts/","research/","vendor/"))}
    assert all(sha(ROOT/f)==v for f,v in h.items())
    remote={k:v for k,v in source["remoteHashes"].items() if k.startswith(p["payload"]+"/") or "installation-manifest" in k}
    for name in ("elite_followthrough.py","elite_followthrough_returns.py","elite_followthrough_design.json"):
        f=Path(__file__).with_name(name);h[str(f.relative_to(ROOT))]=sha(f)
    for f in folder.rglob("*.json"):h[str(f.relative_to(ROOT))]=sha(f)
    h[d["source"]]=sha(ROOT/d["source"])
    jobs=[]
    for c in p["cases"].values():
        board,*_=branch.position(p,c)
        assert len(set(c["actions"]))==2 and set(c["actions"])<={m.uci() for m in fow_moves(board)}
        for op in p["opponents"]:
            for rep in (0,1):
                for a in (0,1):
                    jobs.append(dict(parent=c["index"],opponent=op,action=a,repeat=rep,seed=d["seedBase"]+16*c["index"]+4*rep))
    random.Random(d["seedBase"]).shuffle(jobs)
    pilots=[]
    for seat,op in zip(("white","black"),p["opponents"]):
        c=next(c for c in p["cases"].values() if c["side"]==seat)
        pilots+=sorted([j for j in jobs if j["parent"]==c["index"] and j["opponent"]==op and j["repeat"]==0],key=lambda j:j["action"])
    p.update(jobs=[dict(index=i,**j) for i,j in enumerate(pilots+[j for j in jobs if j not in pilots])],
             hashes=h,remoteHashes=remote,pilots=list(range(4)))
    save(ROOT/"benchmarks/plans"/(p["id"]+".json"),p)
    print(len(jobs),"ordered terminal interventions")


def audit(p,root):
    proof={};points={};moves=Counter();issue=Counter()
    for j in p["jobs"]:
        c=p["cases"][str(j["parent"])]
        out=root/f"branch-{j['index']:04d}"
        moves.update(wire_check(p,root,j));r=read(out/"result.json")
        k=(c["index"],j["opponent"],j["repeat"])
        assert proof.setdefault(k,r["receipt"])==r["receipt"]
        key=(*k,j["action"]);assert key not in points
        points[key]={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[r["result"]]
        for side in ("white","black"):
            for direct,data in packets(out/side):
                if direct=="output" and "row" in data:
                    row=data["row"]
                    issue["internalOverrun"]+=row["decisionSeconds"]>row["budgetSeconds"]+.05
                    issue["loggedErrors"]+=bool(row.get("error"))
    positions=[];totals={}
    for c in p["cases"].values():
        scores={op:[[points[c["index"],op,rep,a] for a in (0,1)] for rep in (0,1)] for op in p["opponents"]}
        positions.append(dict(index=c["index"],family=c["originSeed"],game=c["originGame"],side=c["side"],firstDiff=c["firstDiff"],actions=c["actions"],scores=scores))
    gains=[]
    for op in p["opponents"]:
        counts=[sum(pair[a] for r in positions for pair in r["scores"][op]) for a in (0,1)]
        totals[op]=dict(native=counts[0],expert=counts[1],outOf=2*len(positions))
    for r in positions:
        gains.append(mean(b-a for pairs in r["scores"].values() for a,b in pairs))
    rng=random.Random(p["method"]["seedBase"]+1)
    draws=sorted(mean(rng.choices(gains,k=len(gains))) for _ in range(10000))
    interval=[draws[249],draws[9749]]
    diff=mean(x for x,r in zip(gains,positions) if r["firstDiff"])
    clean=not any(issue.values())
    advance=clean and interval[0]>0 and all(r["expert"]>=r["native"] for r in totals.values()) and diff>0
    return dict(completed=len(points),origins=len(positions),points=totals,meanGain=mean(gains),family95=interval,
                firstMoveAlsoDiffered=diff,issues=issue,terminalPlies=sum(moves.values()),sourceCounts=moves,
                supportsLearningFollowthrough=advance,positions=positions)


def run(p,path):
    root=ROOT/p["output"]
    with compute_slot(p["id"]) as fd:
        root.mkdir(exist_ok=False);save(root/"protocol.json",p)
        try:
            frozen={**pins(p),**roster_pins(p)};verify(frozen);save(root/"pins.json",frozen)
            hw=hardware(p);save(root/"hardware.json",hw);execution.LANES=hw["lanes"]
            slots=root/"startup-slots";slots.mkdir();(slots/"0").touch(exist_ok=False)
            def play(i,lane):
                out=root/f"branch-{i:04d}";out.mkdir(exist_ok=False)
                cmd=[ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--branch",str(i)]
                res=execution.run_logged(cmd,out/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
                return dict(index=i,ok=res["returncode"]==0 and read(out/"result.json")["status"]=="complete")
            def publish(r):
                with (root/"progress.jsonl").open("a") as stream:stream.write(json.dumps(r)+"\n")
                print(r,flush=True)
            for batch in (p["pilots"],[j["index"] for j in p["jobs"] if j["index"] not in p["pilots"]]):
                rows=schedule(batch,hw["lanes"][:len(batch)],play,publish)
                assert all(r["ok"] for r in rows) and len(rows)==len(batch),"failed intervention; preserve attempts"
                if batch==p["pilots"]:
                    pairs={}
                    for i in batch:
                        j=p["jobs"][i];wire_check(p,root,j)
                        k=(j["parent"],j["opponent"],j["repeat"])
                        rcpt=read(root/f"branch-{i:04d}/result.json")["receipt"];assert pairs.setdefault(k,rcpt)==rcpt
                    save(root/"pilots.json",rows)
            checked=audit(p,root)
            start=startup_admission.audit(sorted(root.glob("branch-*/*/startup.jsonl")),1)
            assert start["initializations"]==2*len(p["jobs"]) and start["maximumConcurrentStartup"]==1
            verify(frozen);save(root/"startups.json",start);save(root/"review.json",checked)
        except BaseException as exc:
            save(root/"failure.json",dict(error=repr(exc))); raise


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--register",action="store_true");ap.add_argument("--plan",type=Path);ap.add_argument("--branch",type=int)
    args=ap.parse_args()
    if args.register:
        with compute_slot("seal expert follow-through continuation design"):register()
    else:
        path=args.plan.resolve();p=read(path)
        if args.branch is None:run(p,path)
        else:
            j=p["jobs"][args.branch];assert j["index"]==args.branch
            out=ROOT/p["output"]/f"branch-{args.branch:04d}"
            with patch.object(worker_v3,"startup_slot",one_start),patch.object(branch,"startup_slot",one_start):
                save(out/"result.json",branch.run(p,p["cases"][str(j["parent"])],j,out))
