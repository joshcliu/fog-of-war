"""Cross the first coaching decision with the policy that executes the rest of the game."""
from collections import defaultdict
from pathlib import Path
import argparse
import json
import os
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import qualify_resolve
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save


def point(result,side):
    assert result["status"]=="complete" and result["result"] in ("1-0","0-1","1/2-1/2")
    if result["result"]=="1/2-1/2":
        return .5
    return float((result["result"]=="1-0")==(side=="white"))


def compare(plan,out,previous):
    panels = defaultdict(dict)
    seen = set()
    for j in plan["jobs"]:
        case = plan["cases"][str(j["parent"])]
        label = j["parent"],j["opponent"],j["repeat"],j["action"]
        assert label not in seen
        seen.add(label)
        wire_check(plan,out,j)
        for name,root in (("student",previous),("native",out)):
            result = read(root/f"branch-{j['index']:04d}"/"result.json")
            assert result["job"]==j
            panels[name][label] = point(result,case["side"])
    reports = {}
    for opp in plan["opponents"]:
        deltas = defaultdict(list)
        scores = {n:[0.,0.] for n in panels}
        for case in plan["cases"].values():
            cells = []
            for name in ("student","native"):
                changes = []
                for rep in range(plan["repeats"]):
                    values = [panels[name][case["index"],opp,rep,act] for act in (0,1)]
                    scores[name][0] += values[0];scores[name][1] += values[1]
                    changes.append(values[1]-values[0])
                cells.append(np.mean(changes))
            deltas[case["originSeed"]].append([*cells,cells[1]-cells[0]])
        sums = np.array([np.sum(v,axis=0) for v in deltas.values()])
        sizes = np.array([len(v) for v in deltas.values()])
        rng = np.random.default_rng(184402001)
        draws = rng.integers(len(sizes),size=(10000,len(sizes)))
        boot = sums[draws].sum(1)/sizes[draws].sum(1)[:,None]
        reports[opp] = dict(pointsByFirstAction=scores,maxPoints=plan["repeats"]*len(plan["cases"]),
                            meanGains=(sums.sum(0)/sizes.sum()).tolist(),
                            paired95=np.quantile(boot,[.025,.975],axis=0).tolist(),originSeedFamilies=len(sizes))
    return dict(complete=len(seen),panels=reports,measures=["studentCorrectionGain","nativeCorrectionGain","interaction"],
                firstActionOrder=["student","teacher"],fullGameStrengthClaim=False)


def study(plan,path):
    previous=ROOT/plan["predecessor"]
    prior=read(previous/"protocol.json")
    assert prior["cases"]==plan["cases"] and prior["jobs"]==plan["jobs"]
    assert read(previous/"review.json")["complete"]==len(plan["jobs"])
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False);save(out/"protocol.json",plan)
        artifacts=pins(plan);artifacts.update(roster_pins(plan));verify(artifacts)
        save(out/"pins.json",artifacts)
        hw=hardware(plan);save(out/"hardware.json",hw);execution.LANES=hw["lanes"]
        slots=out/"startup-slots";slots.mkdir()
        for i in range(2):
            (slots/str(i)).touch()
        pre=out/"parity";pre.mkdir()
        affinity=os.sched_getaffinity(0)
        try:
            os.sched_setaffinity(0,hw["lanes"][0])
            qualify_resolve(plan,pre,slots)
        finally:
            os.sched_setaffinity(0,affinity)
        def run(index,lane):
            folder=out/f"branch-{index:04d}";folder.mkdir(exist_ok=False)
            cmd=[ROOT/plan["python"],"-B",ROOT/"benchmarks/correction_returns/branch.py",path,str(index)]
            receipt=execution.run_logged(cmd,folder/"execution",lane,timeout=plan["branchWallSeconds"],slot_fd=fd)
            ok=receipt["returncode"]==0 and read(folder/"result.json")["status"]=="complete"
            return dict(index=index,ok=ok)
        def record(row):
            with (out/"progress.jsonl").open("a") as f:
                f.write(json.dumps(row)+"\n")
        for indices in (range(2),range(2,len(plan["jobs"]))):
            receipts=schedule(indices,hw["lanes"][:min(len(indices),len(hw["lanes"]))],run,record)
            assert len(receipts)==len(indices) and all(r["ok"] for r in receipts)
            if indices.start==0:
                for i in indices:
                    wire_check(plan,out,plan["jobs"][i])
        result=compare(plan,out,previous)
        verify(artifacts);save(out/"review.json",result)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    args=parser.parse_args()
    study(read(args.plan),args.plan.resolve())
