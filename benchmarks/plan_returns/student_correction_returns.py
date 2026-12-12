"""Play native-teacher and original actions, with the frozen student continuing both branches."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from collections import Counter, defaultdict

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import execution,hardware,pins,roster_pins,verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.opponent_portfolio.review import viewrpc
from benchmarks.plan_returns.student_fork_actor import StudentFork
from benchmarks.submission_composition.study import read,save
from research.full_menu_player import Player
from research.terminal_plan_player import load


def play(plan,index):
    job=plan["jobs"][index]
    case=plan["cases"][str(job["parent"])]
    dest=ROOT/plan["output"]/f"branch-{index:04d}"
    native=branch.Actor
    def actor(settings,side,seed,folder,admission):
        if side!=case["side"]:
            return native(settings,side,seed,folder,admission)
        cmd=[str(ROOT/plan["python"]),"-B",str(ROOT/"benchmarks/plan_returns/student_fork_actor.py"),
             "--encoder",str(ROOT/plan["encoder"]),"--weights",str(ROOT/plan["weights"]),
             "--original-seed",str(case["originSeed"]),"--continuation-seed",str(job["studentSeed"])]
        return branch.ResolveActor(cmd,side,folder,admission)
    with patch.object(branch,"Actor",actor):
        result=branch.run(plan,case,job,dest)
    save(dest/"result.json",result)


def check_student(plan,case,job,root,encoder,weights):
    machine=StudentFork(case["side"],encoder,weights,case["originSeed"],job["studentSeed"])
    records=viewrpc(root/f"branch-{job['index']:04d}"/case["side"])
    init,_=next(records)
    assert init==dict(side=case["side"])
    for request, reply in records:
        if request=={"op":"close"}:
            assert reply=={"closed":True}
            break
        replayed=machine.handle(request)
        if request["op"]=="play":
            replayed.pop("seconds")
            assert reply["seconds"]<request["clock"]
            reply={k:v for k,v in reply.items() if k!="seconds"}
        if request["op"]=="force":
            assert reply["original"]==case["studentMove"]
        assert reply==replayed
    assert next(records,None) is None


def evaluate(plan,out):
    encoder=Player(ROOT/plan["encoder"])
    weights=load(ROOT/plan["weights"])
    points=defaultdict(dict)
    sources=Counter()
    reasons=Counter()
    for job in plan["jobs"]:
        case=plan["cases"][str(job["parent"])]
        sources.update(wire_check(plan,out,job))
        check_student(plan,case,job,out,encoder,weights)
        result=read(out/f"branch-{job['index']:04d}/result.json")
        assert result["result"] in ("1-0","0-1","1/2-1/2")
        reasons[result["reason"]]+=1
        value=.5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(case["side"]=="white"))
        key=job["parent"],job["repeat"],job["action"]
        assert key not in points[job["opponent"]]
        points[job["opponent"]][key]=value
    summary={}
    eligible=True
    for opp,rows in points.items():
        scores=[sum(v for (_,_,action),v in rows.items() if action==a) for a in (0,1)]
        groups=defaultdict(list)
        for case in plan["cases"].values():
            i=case["index"]
            diffs=[rows[i,rep,1]-rows[i,rep,0] for rep in range(4)]
            groups[case["originSeed"]].append(np.mean(diffs))
        rng=np.random.default_rng(plan["returnSeed"]+1001)
        clusters=list(groups.values())
        numerators=np.asarray([sum(g) for g in clusters])
        sizes=np.asarray([len(g) for g in clusters])
        draws=rng.integers(len(clusters),size=(10000,len(clusters)))
        ci=np.quantile(numerators[draws].sum(1)/sizes[draws].sum(1),[.025,.975]).tolist()
        eligible &= ci[0]>0
        summary[opp]=dict(student=scores[0],correction=scores[1],maxPoints=4*len(plan["cases"]),
                          difference=(scores[1]-scores[0])/(4*len(plan["cases"])),paired95=ci,seedFamilies=len(groups))
    assert set(summary)=={"release","misty-resolve"}
    return dict(complete=len(plan["jobs"]),sources=sources,reasons=reasons,opponents=summary,
                eligibleForExpandedTraining=bool(eligible),fullGameStrengthClaim=False)


def study(plan,path):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        files=pins(plan);files.update(roster_pins(plan));verify(files)
        save(out/"pins.json",files)
        device=hardware(plan);execution.LANES=device["lanes"];save(out/"hardware.json",device)
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        pre=out/"parity";pre.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,device["lanes"][0])
            branch.qualify_resolve(plan,pre,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        def run(index,lane):
            dest=out/f"branch-{index:04d}"
            dest.mkdir(exist_ok=False)
            rc=execution.run_logged([ROOT/plan["python"],"-B",Path(__file__).resolve(),path,"--index",str(index)],
                                    dest/"execution",lane,timeout=plan["branchWallSeconds"],slot_fd=lock)
            ok=rc["returncode"]==0 and read(dest/"result.json")["status"]=="complete"
            return dict(index=index,ok=ok)
        def publish(row):
            with (out/"progress.jsonl").open("a") as f:f.write(json.dumps(row)+"\n")
        # Exercise each private wire and run the independent verifier on the first
        # interventions before admitting a larger wave. These games remain counted.
        for indices in (range(2),range(2,len(plan["jobs"]))):
            rows=schedule(indices,device["lanes"][:min(len(indices),len(device["lanes"]))],run,publish)
            assert len(rows)==len(indices) and all(r["ok"] for r in rows)
            if indices.start==0:
                for index in indices:
                    wire_check(plan,out,plan["jobs"][index])
                    job=plan["jobs"][index]
                    check_student(plan,plan["cases"][str(job["parent"])],job,out,Player(ROOT/plan["encoder"]),load(ROOT/plan["weights"]))
        final=evaluate(plan,out)
        verify(files);save(out/"review.json",final)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    parser.add_argument("--index",type=int)
    args=parser.parse_args()
    settings=read(args.plan)
    if args.index is None:
        study(settings,args.plan.resolve())
    else:
        play(settings,args.index)
