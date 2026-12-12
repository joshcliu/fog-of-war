"""Measure two native search proposals with both private seats continuing to game end."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import os
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import qualify_resolve
from benchmarks.correction_returns.study import execution,hardware,pins,roster_pins,verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save


def audit(plan,root):
    records={}
    receipts={}
    sources=Counter()
    for j in plan["jobs"]:
        folder=root/f"branch-{j['index']:04d}"
        r=read(folder/"result.json")
        c=plan["cases"][str(j["parent"])]
        sources.update(wire_check(plan,root,j))
        pair=(c["index"],j["repeat"],j["opponent"])
        assert receipts.setdefault(pair,r["receipt"])==r["receipt"]
        pts={"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black"),"1/2-1/2":.5}[r["result"]]
        key=(*pair,j["action"])
        assert key not in records
        records[key]=pts
    groups=list(plan["cases"].values())
    assert len({c["opening"] for c in groups})==len(groups)==len({c["originSeed"] for c in groups})
    assert len(records)==len(receipts)*2==len(groups)*8
    totals={}; diffs=[]
    for opponent in plan["opponents"]:
        matrix=np.array([[[records[c["index"],rep,opponent,action] for action in (0,1)] for rep in (0,1)] for c in groups])
        totals[opponent]=dict(reference=float(matrix[:,:,0].sum()),ensemble=float(matrix[:,:,1].sum()),outOf=2*len(groups))
        diffs.append((matrix[:,:,1]-matrix[:,:,0]).mean(axis=1))
    differences=np.mean(diffs,axis=0)
    rng=np.random.default_rng(plan["seedBase"]+91)
    interval=np.quantile(differences[rng.integers(len(groups),size=(20000,len(groups)))].mean(axis=1),[.025,.975])
    passed=all(t["ensemble"]>t["reference"] for t in totals.values()) and interval[0]>0
    return dict(games=len(records),origins=len(groups),points=totals,verifiedPlies=sum(sources.values()),sources=dict(sources),
                pairedDifference=float(differences.mean()),pairedOpening95=interval.tolist(),passedForBudgetedPlayer=bool(passed))


def run(plan,path):
    root=ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        root.mkdir(exist_ok=False)
        save(root/"protocol.json",plan)
        pinned={**pins(plan),**roster_pins(plan)}
        verify(pinned);save(root/"pins.json",pinned)
        hw=hardware(plan)
        save(root/"hardware.json",hw)
        execution.LANES=hw["lanes"]
        slots=root/"startup-slots";slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        parity=root/"parity";parity.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(plan,parity,slots)
        finally:
            os.sched_setaffinity(0,affinity)

        def play(index,lane):
            folder=root/f"branch-{index:04d}";folder.mkdir(exist_ok=False)
            cmd=[ROOT/plan["python"],"-B",ROOT/"benchmarks/correction_returns/branch.py",path,str(index)]
            receipt=execution.run_logged(cmd,folder/"execution",lane,timeout=plan["branchWallSeconds"],slot_fd=lock)
            return dict(index=index,ok=receipt["returncode"]==0 and read(folder/"result.json")["status"]=="complete")

        def publish(row):
            with (root/"progress.jsonl").open("a") as f:
                f.write(json.dumps(row)+"\n")
        try:
            for indices in (list(range(4)),list(range(4,len(plan["jobs"])))):
                done=schedule(indices,hw["lanes"][:len(indices)],play,publish)
                assert len(done)==len(indices) and all(r["ok"] for r in done)
                if indices[0]==0:
                    for i in indices:
                        wire_check(plan,root,plan["jobs"][i])
                    for i in (0,2):
                        assert read(root/f"branch-{i:04d}"/"result.json")["receipt"]==read(root/f"branch-{i+1:04d}"/"result.json")["receipt"]
                    save(root/"pilots.json",done)
            verify(pinned)
            save(root/"review.json",audit(plan,root))
        except BaseException as exc:
            save(root/"failure.json",dict(error=repr(exc)))
            raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",type=Path,required=True)
    args=ap.parse_args()
    run(read(args.plan),args.plan.resolve())
