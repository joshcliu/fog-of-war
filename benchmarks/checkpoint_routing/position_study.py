"""Measure conditional terminal returns from two frozen searches at the same private position."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
if __name__ == "__main__":
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.checkpoint_routing.position_policy import features, fit, predict
from benchmarks.compute_slot import compute_slot
from benchmarks.continuation_value.actor_v3 import digest
from benchmarks.continuation_value.worker_v3 import Actor
from benchmarks.correction_returns.branch import position
from benchmarks.correction_returns.study import execution, hardware, verify
from benchmarks.material_exchange.study import play_one, qualify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.sketch5_parallel import save as replace
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves


def query(p, i):
    root = ROOT / p["output"]
    parent = root / f"query-{i:03d}"
    case = p["cases"][str(i)]
    board, _, clocks, receipts = position(p,case)
    side = case["side"]
    current = receipts[side]
    req = {k:current[k] for k in ("observations","ownMoves")}
    menu = sorted(m.uci() for m in fow_moves(board))
    assert case["legal"] == menu and case["features"] == features(side,req["observations"],menu)
    clock = clocks[int(side=="black")]
    jobs = {}
    for repeat in (0,1):
        seed = p["seedBase"] + 64*i + 2*repeat
        reference = None
        order = ["live","tactical"] if (i+repeat)%2==0 else ["tactical","live"]
        for label in order:
            folder = parent/f"{label}-{repeat}"
            actor = Actor(dict(python=p["nativePython"],payload=p["proposers"][label]),side,seed,folder,root/"startup-slots")
            try:
                state = actor.call(dict(op="restore",seconds=120.,**req),125.)
                assert state["complete"] and state["endpoint"]==state["ply"]==case["ply"]
                assert state["observation"]==req["observations"][-1] and state["legal"]==menu
                assert state["transcriptSha256"]==digest(req)
                receipt = (state["digest"],state["worlds"],digest(state["updates"]))
                if reference is not None:
                    assert receipt==reference, "starting belief differs between experts at common seed"
                reference=receipt
                start=time.monotonic()
                reply=actor.call(dict(op="play", clock=clock, increment=2., iterations=None),min(9.,clock+.35))
                elapsed=time.monotonic()-start
                row=reply["row"]
                assert reply["legal"]==menu and reply["move"]==row["move"] and row["move"] in menu
                assert reply["observation"]==req["observations"][-1] and reply["ply"]==case["ply"]
                assert "liveBelief" in row and ("tacticalFrontier" in row)==(label=="tactical")
                assert not str(row["error"] or "").startswith("search integrity:") and 0<=elapsed<clock
                assert elapsed<=row["budgetSeconds"]+.35
                jobs[f"{label}-{repeat}"]=dict(move=row["move"],elapsed=elapsed,source=row["source"],
                    error=row["error"],receipt=receipt,worlds=row["currentWorlds"],roots=row["roots"],
                    iterations=row["iterations"],redirects=row.get("tacticalFrontier",{}).get("replaced",0))
            finally:
                actor.close()
            assert read(folder/"exit.json")["returncode"]==0
    save(parent/"decisions.json",jobs)


def shortlist(p,out):
    design=read(ROOT/p["design"])
    selected={}
    counts=Counter()
    supply=Counter()
    for c in p["cases"].values():
        i=c["index"]
        decisions=read(out/f"query-{i:03d}/decisions.json")
        pair=[decisions[f"{expert}-0"] for expert in ("live","tactical")]
        for expert in ("live","tactical"):
            counts[expert+"RepeatDisagreement"]+=decisions[expert+"-0"]["move"]!=decisions[expert+"-1"]["move"]
        if any(r["source"]!="search" or r["worlds"]<=0 or len(c["legal"])<2 for r in pair):
            counts["outsideBothSearches"]+=1
            continue
        counts["bothSearch"]+=1
        if pair[0]["move"]==pair[1]["move"]:
            counts["sameFirstMove"]+=1
            continue
        counts["firstDisagreements"]+=1
        counts["bothRepeatTheirProposal"]+=all(decisions[e+"-0"]["move"]==decisions[e+"-1"]["move"] for e in ("live","tactical"))
        counts["tacticalActuallyRedirected"]+=pair[1]["redirects"]>0
        supply[c["split"]]+=1
        if supply[c["split"]] <= design["maximumDisagreementsPerSplit"]:
            selected[str(i)]=dict(c, actions=[r["move"] for r in pair],rootSeconds=max(r["elapsed"] for r in pair))
    proceed=all(supply[s]>=8 for s in ("development","holdout"))
    record=dict(queries=4*len(p["cases"]),positions=len(p["cases"]),counts=counts,
                available=supply,chosen=Counter(c["split"] for c in selected.values()),proceed=proceed)
    save(out/"proposal-review.json",record)
    save(out/"disagreements.json",selected)
    return selected,proceed


def branch_schedule(p,cases):
    jobs=[]
    for c in cases.values():
        for oi,op in enumerate(("release","live")):
            for repeat in (0,1):
                seed=p["seedBase"]+100000+64*c["index"]+8*oi+2*repeat
                for a in (0,1):
                    jobs.append(dict(parent=c["index"],opponent=op,repeat=repeat,action=a,seed=seed))
    pilot=jobs[:2]+jobs[4:6]
    others=[j for j in jobs if j not in pilot]
    random.Random(p["seedBase"]).shuffle(others)
    return [dict(index=i,**j) for i,j in enumerate(pilot+others)]


def score_split(p,root,split):
    points={}
    receipts={}
    plies=0
    for j in p["jobs"]:
        c=p["cases"][str(j["parent"])]
        if c["split"]!=split: continue
        folder=root/f"branch-{j['index']:04d}"
        plies+=wire_check(p,root,j).total()
        r=read(folder/"result.json")
        for side in ("white","black"):
            label="live" if side==c["side"] else j["opponent"]
            cmd=read(folder/side/"command.json")
            assert cmd[cmd.index("--payload")+1].endswith("/"+p["defenders"][label])
            for call,response in viewrpc(folder/side):
                if call.get("op")=="play":
                    assert ("liveBelief" in response["row"])==(label=="live")
        key=(c["index"],j["opponent"],j["repeat"])
        assert receipts.setdefault(key,(j["seed"],r["receipt"]))==(j["seed"],r["receipt"])
        assert (*key,j["action"]) not in points
        points[(*key,j["action"])]={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[r["result"]]
    rows=[]
    for c in p["cases"].values():
        if c["split"]==split:
            arms={o:[sum(points[c["index"],o,r,a] for r in (0,1)) for a in (0,1)] for o in ("live","release")}
            rows.append(dict(index=c["index"],features=c["features"],byOpponent=arms,
                             gain=sum(ar[1]-ar[0] for ar in arms.values())/4))
    return rows,plies


def evaluate(p,root):
    train,n=score_split(p,root,"development")
    model=fit([r["features"] for r in train],[r["gain"] for r in train])
    choices={str(c["index"]):int(predict(model,c["features"])>0) for c in p["cases"].values() if c["split"]=="holdout"}
    frozen=dict(model=model,choices=choices,trainedOn=[r["index"] for r in train])
    if (root/"selector.json").exists():
        assert frozen==read(root/"selector.json")
    else: save(root/"selector.json",frozen)
    holdout,m=score_split(p,root,"holdout")
    totals={}
    for op in ("release","live"):
        values=[r["byOpponent"][op] for r in holdout]
        totals[op]=dict(live=sum(v[0] for v in values),tactical=sum(v[1] for v in values),
                        selected=sum(v[choices[str(r["index"])]] for r,v in zip(holdout,values,strict=True)),
                        denominator=len(values)*2)
    rng=np.random.default_rng(p["seedBase"]+17)
    sample=rng.integers(len(holdout),size=(20000,len(holdout)))
    diffs={}
    for a,name in enumerate(("live","tactical")):
        delta=np.array([sum(v[choices[str(r["index"])]]-v[a] for v in r["byOpponent"].values())/4 for r in holdout])
        diffs[name]=dict(gain=float(delta.mean()),paired95=np.quantile(delta[sample].mean(axis=1),[.025,.975]).tolist())
    counts=Counter(choices.values())
    passed=min(counts[0],counts[1])>=4 and all(t["selected"]>=max(t["live"],t["tactical"]) for t in totals.values()) and min(v["paired95"][0] for v in diffs.values())>0
    return dict(terminalBranches=len(p["jobs"]),legalPlies=n+m,development=train,holdout=holdout,
                selections=dict(live=counts[0],tactical=counts[1]),points=totals,differences=diffs,
                selectorSha256=sha(root/"selector.json"),eligibleForFullGames=bool(passed))


def run(p,path):
    with compute_slot(p["id"]) as slot:
        out=ROOT/p["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        try:
            pins={**p["hashes"],**p["remoteHashes"]}
            verify(pins)
            save(out/"pins.json",pins)
            hw=hardware(p)
            save(out/"hardware.json",hw)
            execution.LANES=hw["lanes"]
            slots=out/"startup-slots"
            slots.mkdir()
            for i in (0,1): (slots/str(i)).touch(exist_ok=False)
            parity=out/"parity"
            parity.mkdir()
            before=os.sched_getaffinity(0)
            try:
                os.sched_setaffinity(0,hw["lanes"][0])
                qualify(p,parity,slots)
            finally: os.sched_setaffinity(0,before)
            def stage(kind,indices,plan_path):
                results=[]
                def worker(i,lane):
                    directory=out/(f"query-{i:03d}" if kind=="query" else f"branch-{i:04d}")
                    directory.mkdir()
                    cmd=[ROOT/p["python"],"-B",ROOT/p["runner"],"--plan",plan_path,"--"+kind,str(i)]
                    stats=execution.run_logged(cmd,directory/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=slot)
                    return dict(index=i,ok=stats["returncode"]==0)
                def publish(row):
                    results.append(row)
                    with (out/"progress.jsonl").open("a") as f: f.write(json.dumps(dict(stage=kind,**row))+"\n")
                    replace(out/"progress.json",dict(stage=kind,completed=len(results),expected=len(indices),failed=sum(not r["ok"] for r in results)))
                rows=schedule(indices,hw["lanes"][:len(indices)],worker,publish)
                assert len(rows)==len(indices) and all(r["ok"] for r in rows), (kind,"retained failed workers")
            stage("query",[0],path)
            stage("query",list(range(1,len(p["cases"]))),path)
            verify(pins)
            selected,proceed=shortlist(p,out)
            if not proceed:
                replace(out/"progress.json",dict(stage="completed",gate="insufficient paired disagreements",games=0))
                return
            effective=dict(p,cases=selected,jobs=branch_schedule(p,selected))
            branch_path=out/"continuations.json"
            save(branch_path,effective)
            stage("branch",list(range(4)),branch_path)
            for i in range(4): wire_check(effective,out,effective["jobs"][i])
            for i in (0,2): assert read(out/f"branch-{i:04d}/result.json")["receipt"]==read(out/f"branch-{i+1:04d}/result.json")["receipt"]
            save(out/"pilots.json",dict(passed=4))
            stage("branch",list(range(4,len(effective["jobs"]))),branch_path)
            verify(pins)
            review=evaluate(effective,out)
            save(out/"review.json",review)
            replace(out/"progress.json",dict(stage="completed",games=review["terminalBranches"],passed=review["eligibleForFullGames"]))
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e)))
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--query",type=int)
    group.add_argument("--branch",type=int)
    group.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    plan=read(args.plan)
    if args.query is not None: query(plan,args.query)
    elif args.branch is not None: play_one(plan,plan["jobs"][args.branch],ROOT/plan["output"]/f"branch-{args.branch:04d}")
    elif args.verify:
        root=ROOT/plan["output"]
        with compute_slot("verify paired expert returns"):
            pins=read(root/"pins.json")
            assert read(root/"protocol.json")==plan and pins=={**plan["hashes"],**plan["remoteHashes"]}
            verify({k:v for k,v in pins.items() if (ROOT/k).is_file()})
            effective=read(root/"continuations.json")
            assert effective["cases"]==read(root/"disagreements.json") and effective["jobs"]==branch_schedule(plan,effective["cases"])
            assert evaluate(effective,root)==read(root/"review.json")
    else: run(plan,args.plan.resolve())
