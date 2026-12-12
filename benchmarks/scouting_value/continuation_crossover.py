"""Cross a first-move intervention with the focal policy that continues to terminal."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_reach.displaced_returns import play_one
from benchmarks.continual_search import startup_admission
from benchmarks.correction_returns.study import execution,hardware,pins,roster_pins,verify
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save


def package(p,job):
    return p["payload"] if job["continuer"]=="release" else p["tacticalPayload"]


def audit(p,root,indices):
    plies=Counter();events=Counter();receipts={};histories={}
    for i in indices:
        j=p["jobs"][i];c=p["cases"][str(j["parent"])]
        base=root/f"branch-{i:04d}"
        plies.update(wire_check(p,root,j))
        result=read(base/"result.json")
        key=j["parent"],j["opponent"],j["repeat"]
        assert histories.setdefault(key,{s:r["history"] for s,r in result["receipt"].items()})=={s:r["history"] for s,r in result["receipt"].items()}
        assert receipts.setdefault((*key,j["continuer"]),result["receipt"])==result["receipt"]
        folder=base/c["side"]
        cmd=read(folder/"command.json")
        assert cmd[cmd.index("--payload")+1]==str(ROOT/package(p,j))
        label=read(ROOT/package(p,j)/"package-manifest.json")["candidate"]
        assert read(folder/"metrics.launch.json")["candidate"]==label
        for seat in ("white","black"):
            for line in (base/seat/"private-rpc.jsonl").open():
                event=json.loads(line); v=event["value"]
                if event["direction"]!="output" or "row" not in v:continue
                row=v["row"]
                events["internalOverruns"]+=row["decisionSeconds"]>row["budgetSeconds"]+.05
                events["turnErrors"]+=bool(row.get("error"))
                if seat==c["side"] and row["source"]=="search":
                    events["focalSearched"]+=1
                    assert ("threatReply" in row)==(j["continuer"]=="threat")
    return dict(sources=plies,events=events,verifiedPlies=sum(plies.values()))


def score(p,root):
    shape=(len(p["cases"]),2,2,2,2)
    y=np.full(shape,np.nan)
    for j in p["jobs"]:
        c=p["cases"][str(j["parent"])]
        r=read(root/f"branch-{j['index']:04d}"/"result.json")
        outcome=r["result"]
        a=(j["parent"],p["opponents"].index(j["opponent"]),int(j["continuer"]=="threat"),j["repeat"],j["action"])
        assert np.isnan(y[a]) and outcome in ("1-0","0-1","1/2-1/2")
        y[a]=.5 if outcome=="1/2-1/2" else float((outcome=="1-0")==(c["side"]=="white"))
    assert np.isfinite(y).all()
    diff=y[:,:,:,:,1]-y[:,:,:,:,0]
    by_actor=diff.mean(axis=1)
    hetero=(by_actor[:,1]-by_actor[:,0])/2
    separate=np.zeros((len(y),2))
    for first,second in ((0,1),(1,0)):
        choice=np.sign(by_actor[:,:,first])-np.sign(by_actor[:,:,first].mean(axis=1))[:,None]
        separate+=(choice[:,None,:]*diff[:,:,:,second]).mean(axis=2)/4
    x=np.column_stack([hetero.prod(axis=-1),separate.mean(axis=1)])
    ix=np.random.default_rng(p["method"]["bootstrapSeed"]).integers(len(x),size=(10000,len(x)))
    ci=np.quantile(x[ix].mean(axis=1),[.025,.975],axis=0).T
    return dict(pointsByDefenderContinuerAction=y.sum(axis=(0,3)).tolist(),outOfPerCell=len(y)*2,
                commonMoveEffect=float(diff.mean()),continuerEffect=float(y[:,:,1].mean()-y[:,:,0].mean()),
                interactionSquared=float(x[:,0].mean()),specialistGain=float(x[:,1].mean()),
                specialistByDefender=separate.mean(axis=0).tolist(),intervals=ci.tolist(),
                qualifiedOnReturns=bool(min(ci[:,0])>0 and min(separate.mean(axis=0))>=0))


def run(p,path):
    with compute_slot(p["id"]) as fd:
        root=ROOT/p["output"];root.mkdir(exist_ok=False);save(root/"protocol.json",p)
        try:
            frozen={**pins(p),**roster_pins(p)}
            mover=ROOT/p["tacticalPayload"];manifest=read(mover/"package-manifest.json")
            assert manifest["candidate"]==p["method"]["tacticalLabel"]
            frozen.update({str((mover/k).relative_to(ROOT)):v["sha256"] for k,v in manifest["files"].items()})
            verify(frozen);save(root/"pins.json",frozen)
            hw=hardware(p);execution.LANES=hw["lanes"];save(root/"hardware.json",hw)
            slots=root/"startup-slots";slots.mkdir();(slots/"0").touch(exist_ok=False)
            def play(i,lane):
                dest=root/f"branch-{i:04d}";dest.mkdir(exist_ok=False)
                command=[ROOT/p["python"],"-B",Path(__file__).resolve(),path,"--branch",str(i)]
                x=execution.run_logged(command,dest/"execution",lane,timeout=p["branchWallSeconds"],slot_fd=fd)
                return dict(index=i,ok=x["returncode"]==0 and read(dest/"result.json")["status"]=="complete")
            def record(row):
                with (root/"progress.jsonl").open("a") as h:h.write(json.dumps(row)+"\n")
                print(row,flush=True)
            for indices in (p["pilots"],[j["index"] for j in p["jobs"] if j["index"] not in p["pilots"]]):
                finished=schedule(indices,hw["lanes"][:len(indices)],play,record)
                assert len(finished)==len(indices) and all(r["ok"] for r in finished)
                if indices==p["pilots"]:
                    checked=audit(p,root,indices)
                    assert not checked["events"]["turnErrors"] and not checked["events"]["internalOverruns"],checked
                    save(root/"pilots.json",checked)
            checked=audit(p,root,range(len(p["jobs"])))
            starts=startup_admission.audit(sorted(root.glob("branch-*/*/startup.jsonl")),1)
            assert starts["initializations"]==len(p["jobs"])*2 and starts["maximumConcurrentStartup"]==1
            result=score(p,root);verify(frozen)
            qualified=result["qualifiedOnReturns"] and not any(checked["events"][k] for k in ("internalOverruns","turnErrors"))
            save(root/"review.json",dict(completed=len(p["jobs"]),**checked,returns=result,startup=starts,qualified=qualified))
        except BaseException as e:
            save(root/"failure.json",dict(error=repr(e)));raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path);parser.add_argument("--branch",type=int)
    args=parser.parse_args();path=args.plan.resolve();p=read(path)
    if args.branch is None:run(p,path)
    else:
        j=p["jobs"][args.branch];assert j["index"]==args.branch
        play_one(dict(p,focalPayload=package(p,j)),j,ROOT/p["output"]/f"branch-{args.branch:04d}")
