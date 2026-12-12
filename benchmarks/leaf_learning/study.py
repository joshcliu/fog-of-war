"""Matched full-game playing test of learned values inside the native search tree."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.correction_returns.study import roster_pins
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save,sha,play
from benchmarks.leaf_learning.package import build,NAME


def game(plan,index):
    import referee
    spec=plan["games"][index]
    arm=spec["arm"]
    armplan=dict(plan,output=plan["output"]+"/"+arm)
    run_match=referee.run_match
    def named_match(*args,**kwargs):
        kwargs[spec["color"]+"_name"]=NAME if arm=="learned" else plan["releaseLabel"]
        return run_match(*args,**kwargs)
    with patch.object(referee,"run_match",named_match):
        play(armplan,index)
    d=ROOT/armplan["output"]/spec["id"]/"game"
    label=read(d/"candidate.launch.json")["candidate"]
    assert label==(NAME if arm=="learned" else plan["releaseLabel"])
    rows=[json.loads(line) for line in (d/"candidate.jsonl").read_text().splitlines()]
    assert rows and all(not r.get("error") for r in rows)
    counts=Counter()
    for r in rows:
        assert ("learnedLeaves" in r)==(arm=="learned")
        counts.update(r.get("learnedLeaves",{}))
    # A very short game may contain only forced moves; report activation by game.
    save(d/"leaf-audit.json",dict(label=label,turns=len(rows),coverage=dict(counts),
        searchIterations=sum(r.get("iterations") or 0 for r in rows),
        sources=dict(Counter(r.get("source") for r in rows)),
        emptyWorldTurns=sum(r.get("currentWorlds")==0 for r in rows),
        seconds=sum(r["decisionSeconds"] for r in rows)))


def study(plan,path):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        pins={**roster_pins(plan),**plan["hashes"],**plan["remoteHashes"]}
        def verify():
            for name,digest in pins.items():
                assert sha(ROOT/name)==digest,name
        stages={}
        def progress(status):
            tmp=out/"progress.tmp"
            tmp.write_text(json.dumps(dict(status=status,checkedAt=datetime.now(timezone.utc).isoformat(),stages=stages)))
            tmp.replace(out/"progress.json")
        try:
            verify()
            progress("building and checking live search")
            artifact=build(plan,out)
            for arm in ("release","learned"):
                package=out/arm/"package"
                pins.update({str((package/k).relative_to(ROOT)):v["sha256"]
                             for k,v in read(package/"package-manifest.json")["files"].items()})
            save(out/"frozen-inputs.json",pins)
            hw=hardware(plan["resources"],plan["resources"]["maximumWorkers"])
            lanes=parallel.LANES=hw["lanes"]
            save(out/"hardware.json",hw)
            os.sched_setaffinity(0,{cpu for lane in lanes for cpu in lane})
            slots=out/"startup-slots"
            slots.mkdir()
            for i in range(plan["resources"]["startupSlots"]):
                (slots/str(i)).touch()
            for arm in ("release","learned"):
                (out/arm/"startup-slots").symlink_to(slots,target_is_directory=True)
            rows=[]
            start=time.monotonic()
            def run(i,lane):
                assert time.monotonic()-start<plan["wallSeconds"]-plan["maxGameSeconds"]
                g=plan["games"][i]
                d=out/g["arm"]/g["id"]
                cmd=[ROOT/plan["python"],"-B",Path(__file__).resolve(),"--plan",path.resolve(),"--game",str(i)]
                proc=parallel.run_logged(cmd,d,lane,timeout=plan["maxGameSeconds"],slot_fd=fd)
                summary=d/"game/summary.json"
                return dict(index=i,ok=proc["returncode"]==0 and (d/"game/leaf-audit.json").is_file(),
                            game=read(summary) if summary.exists() else None)
            def publish(result):
                with (out/"attempts.jsonl").open("a") as f:
                    f.write(json.dumps(result)+"\n")
                g=plan["games"][result["index"]]
                data=stages.setdefault("/".join([g["stage"],g["arm"],g["opponent"]]),dict(games=0,points=0.,failures=0))
                summary=result["game"]
                data["games"]+=int(bool(summary))
                data["points"]+=(summary or {}).get("score") or 0.
                data["failures"]+=int(not result["ok"] or bool((summary or {}).get("failure")))
                progress("playing "+g["stage"])
            for stage in ("safety","population"):
                batch=[i for i,g in enumerate(plan["games"]) if g["stage"]==stage]
                progress("starting "+stage)
                observed=schedule(batch,lanes[:len(batch)],run,publish)
                assert len(observed)==len(batch) and all(r["ok"] and not r["game"]["failure"] for r in observed)
                rows.extend(r["game"] for r in observed)
                active=[read(out/g["arm"]/g["id"]/"game/leaf-audit.json")["coverage"] for g in rows
                        if g["arm"]=="learned" and g["stage"]==stage]
                assert active and sum(v.get("changedChildren",0) for v in active)>0
            total={}
            for op in plan["opponents"]:
                arms={a:{(g["seed"],g["color"]):g["score"] for g in rows
                         if g["opponent"]==op and g["arm"]==a and g["stage"]=="population"}
                      for a in ("release","learned")}
                assert arms["release"].keys()==arms["learned"].keys() and len(arms["release"])==24
                assert len({s for s,c in arms["release"]})==12
                total[op]={a:sum(scores.values()) for a,scores in arms.items()}
            audit=startup_audit(sorted(out.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
            assert audit["initializations"]==2*len(rows)
            save(out/"startup-audit.json",audit)
            verify()
            save(out/"review.json",dict(pointsOutOf24=total,games=len(rows),failures=0,package=artifact["archive"],
                 eligible=all(v["learned"]>=15 and v["learned"]>v["release"] for v in total.values())))
            progress("completed")
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error),detail=getattr(error,"private_diagnostics","")))
            progress("stopped for review")
            raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    parser.add_argument("--game",type=int)
    args=parser.parse_args()
    plan=read(args.plan)
    if args.game is None:
        study(plan,args.plan)
    else:
        game(plan,args.game)
