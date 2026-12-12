"""Play and independently audit interventions on RC4's unpublished move proposals."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search import startup_admission
from benchmarks.continuation_value import worker_v3
from benchmarks.correction_returns import branch
from benchmarks.correction_returns.study import execution, hardware, pins, roster_pins, verify
from benchmarks.full_belief.twin_remainder import one_start
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save

LABEL = "Fogitos Memory Growth 128 RC4"


def play_one(plan, job, folder):
    case = plan["cases"][str(job["parent"])]
    def actor(config, side, seed, directory, slots):
        package = plan["focalPayload"] if side == case["side"] else plan["payload"]
        return worker_v3.Actor(dict(config, payload=package),side,seed,directory,slots)
    with patch.object(branch, "Actor", actor), patch.object(worker_v3, "startup_slot", one_start), patch.object(branch, "startup_slot", one_start):
        save(folder/"result.json", branch.run(plan,case,job,folder))


def review_branch(plan, root, job):
    case=plan["cases"][str(job["parent"])]
    output=root/f"branch-{job['index']:04d}"
    sources=wire_check(plan,root,job)
    folder=output/case["side"]
    assert read(folder/"metrics.launch.json")["candidate"]==LABEL
    command=read(folder/"command.json")
    assert command[command.index("--payload")+1]==str(ROOT/plan["focalPayload"])
    searched=overruns=0
    for line in (folder/"private-rpc.jsonl").open():
        event=json.loads(line)
        state=event["value"]
        if event["direction"]=="output" and "row" in state:
            r=state["row"]
            assert "memoryGrowth" in r and "fastMaterial" in r
            searched+=bool(r["iterations"])
            overruns+=r["decisionSeconds"]>r["budgetSeconds"]+.05
    return sources,searched,overruns


def contrast(groups):
    vals=[mean(v) for v in groups.values()]
    if not vals:
        return dict(families=0,gain=None,interval=None)
    rng=random.Random(1837142000)
    draws=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
    return dict(families=len(vals),gain=mean(vals),interval=[draws[249],draws[9749]])


def grade(plan, root):
    sources=Counter(); searched=overruns=0; by_arm={};receipts={}
    for j in plan["jobs"]:
        src,count,late=review_branch(plan,root,j)
        sources.update(src);searched+=count;overruns+=late
        c=plan["cases"][str(j["parent"])]
        result=read(root/f"branch-{j['index']:04d}/result.json")
        key=(j["parent"],j["opponent"],j["repeat"])
        assert receipts.setdefault(key,result["receipt"])==result["receipt"]
        points={"1/2-1/2":.5,"1-0":float(c["side"]=="white"),"0-1":float(c["side"]=="black")}
        by_arm[(*key,j["action"])]=points[result["result"]]
    positions=[]
    for c in plan["cases"].values():
        scored={}
        for op in plan["opponents"]:
            pairs=[[by_arm[c["index"],op,r,a] for a in (0,1)] for r in (0,1)]
            scored[op]=dict(pairs=pairs,delta=mean(s[1]-s[0] for s in pairs))
        positions.append(dict(**c,scores=scored))
    panel={}
    inventory=read(ROOT/plan["discovery"]/"private-selection.json")
    for section in plan["method"]["panels"]:
        originals=[g for g in inventory if g["panel"]==section]
        primary={p["originGame"]:p for p in positions if p["panel"]==section and p["primary"]}
        transfer_eligible={c["originSeed"] for c in primary.values() if c["switch"]}
        summary={}
        for op in plan["opponents"]:
            grouped={k:defaultdict(list) for k in ("unconditional","conditional","conditionalMinusUnconditional")}
            eligible=defaultdict(list)
            for g in originals:
                c=primary.get(g["originGame"])
                unconditional=c["scores"][op]["delta"] if c else 0.
                conditional=unconditional if c and c["switch"] else 0.
                for k,v in zip(grouped,(unconditional,conditional,conditional-unconditional)):
                    grouped[k][g["originSeed"]].append(v)
                if c and c["switch"]:
                    eligible[g["originSeed"]].append(conditional)
            summary[op]={k:contrast(v) for k,v in grouped.items()}
            summary[op]["conditionalOnSwitch"]=contrast(eligible)
        panel[section]=dict(games=len(originals),primaryDisagreements=len(primary),
                            firstDisagreementWouldSwitch=sum(c["switch"] for c in primary.values()),
                            eligibleFamilies=len(transfer_eligible),opponents=summary)
    transfer=panel["transfer"]
    ok=transfer["eligibleFamilies"]>=8 and not overruns and all(
        s["conditional"]["interval"][0]>0 and s["conditionalMinusUnconditional"]["gain"]>=0 for s in transfer["opponents"].values())
    return dict(completed=len(plan["jobs"]),panels=panel,positions=positions,verifiedPlies=sum(sources.values()),
                sources=sources,focalSearched=searched,focalInternalOverruns=overruns,eligibleForNewScreen=ok)


def run(path,p):
    with compute_slot(p["id"]) as fd:
        root=ROOT/p["output"];root.mkdir(exist_ok=False)
        save(root/"protocol.json",p)
        try:
            frozen={**pins(p),**roster_pins(p)}
            manifest=ROOT/p["focalPayload"]/"package-manifest.json"
            assert read(manifest)["candidate"]==LABEL
            frozen.update({str(manifest.parent.relative_to(ROOT)/k):v["sha256"] for k,v in read(manifest)["files"].items()})
            verify(frozen);save(root/"pins.json",frozen)
            hw=hardware(p);save(root/"hardware.json",hw);execution.LANES=hw["lanes"]
            slots=root/"startup-slots";slots.mkdir();(slots/"0").touch(exist_ok=False)
            def play(i,lane):
                dest=root/f"branch-{i:04d}";dest.mkdir(exist_ok=False)
                cmd=[ROOT/p["python"],"-B",Path(__file__).resolve(),"--plan",path,"--branch",str(i)]
                stats=execution.run_logged(cmd,dest/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
                return dict(index=i,ok=stats["returncode"]==0 and read(dest/"result.json")["status"]=="complete")
            def record(r):
                with (root/"progress.jsonl").open("a") as f:
                    f.write(json.dumps(r)+"\n")
                print(r,flush=True)
            for indices in (p["pilots"],[j["index"] for j in p["jobs"] if j["index"] not in p["pilots"]]):
                done=schedule(indices,hw["lanes"][:len(indices)],play,record)
                assert len(done)==len(indices) and all(r["ok"] for r in done),"branch failure; preserve started jobs"
                if indices==p["pilots"]:
                    pairs={}
                    for i in indices:
                        j=p["jobs"][i];review_branch(p,root,j)
                        receipt=read(root/f"branch-{i:04d}/result.json")["receipt"]
                        key=(j["parent"],j["opponent"],j["repeat"])
                        assert pairs.setdefault(key,receipt)==receipt
                    save(root/"pilots.json",done)
            checked=grade(p,root)
            start=startup_admission.audit(sorted(root.glob("branch-*/*/startup.jsonl")),1)
            assert start["initializations"]==len(p["jobs"])*2 and start["maximumConcurrentStartup"]==1
            verify(frozen);save(root/"startups.json",start);save(root/"review.json",checked)
        except BaseException as error:
            save(root/"failure.json",dict(error=repr(error)))
            raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",required=True,type=Path);ap.add_argument("--branch",type=int)
    args=ap.parse_args();path=args.plan.resolve();plan=read(path)
    if args.branch is None:
        run(path,plan)
    else:
        j=plan["jobs"][args.branch]
        assert j["index"]==args.branch
        play_one(plan,j,ROOT/plan["output"]/f"branch-{args.branch:04d}")
