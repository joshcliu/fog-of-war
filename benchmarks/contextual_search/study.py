"""Play a matched whole-game comparison of the original release and private-reply search."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit as audit_startups
from benchmarks.correction_returns.study import roster_pins
from benchmarks.contextual_search.qualify import build
from benchmarks.contextual_search.response import NAME
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read,save,sha,play


def game(plan,i):
    g=plan["games"][i]
    arm=g["arm"]
    root=ROOT/plan["output"]/arm
    armplan=dict(plan,output=str(root.relative_to(ROOT)))
    play(armplan,i)
    folder=root/g["id"]/"game"
    rows=[json.loads(line) for line in (folder/"candidate.jsonl").read_text().splitlines()]
    launch=read(folder/"candidate.launch.json")
    assert rows and not any(r.get("error") for r in rows)
    if arm=="replies":
        assert launch["candidate"]==NAME
        active=[r["contextReplies"] for r in rows]
        assert all(r["missing"]==0 for r in active) and any(r["used"]>0 for r in active)
        result=dict(decisions=len(rows),activeDecisions=sum(r["used"]>0 for r in active),used=sum(r["used"] for r in active))
    else:
        assert arm=="release" and launch["candidate"]==plan["releaseLabel"] and all("contextReplies" not in r for r in rows)
        result=dict(decisions=len(rows),activeDecisions=0,used=0)
    save(folder/"reply-audit.json",dict(**result,candidate=launch["candidate"],passed=True))


def study(plan,path):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as fd:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        frozen={**roster_pins(plan),**plan["hashes"],**plan["remoteHashes"]}
        def verify():
            for k,v in frozen.items():assert sha(ROOT/k)==v,k
        stages={}
        def progress(status):
            tmp=out/"progress.tmp"
            tmp.write_text(json.dumps(dict(status=status,checkedAt=datetime.now(timezone.utc).isoformat(),stages=stages)))
            tmp.replace(out/"progress.json")
        try:
            verify();progress("building and qualifying")
            receipt=build(plan,out)
            for arm in ("release","replies"):
                d=out/arm/"package"
                manifest=read(d/"package-manifest.json")
                frozen.update({str((d/n).relative_to(ROOT)):v["sha256"] for n,v in manifest["files"].items()})
            save(out/"frozen-inputs.json",frozen)
            hw=hardware(plan["resources"],plan["resources"]["maximumWorkers"])
            lanes=parallel.LANES=hw["lanes"];save(out/"hardware.json",hw)
            os.sched_setaffinity(0,{c for lane in lanes for c in lane})
            slots=out/"startup-slots";slots.mkdir()
            for j in range(plan["resources"]["startupSlots"]):(slots/str(j)).touch()
            for arm in ("release","replies"):(out/arm/"startup-slots").symlink_to(slots,target_is_directory=True)
            started=time.monotonic()
            def run(i,lane):
                assert time.monotonic()-started<plan["wallSeconds"]-plan["maxGameSeconds"]
                g=plan["games"][i];folder=out/g["arm"]/g["id"]
                command=[ROOT/plan["python"],"-B",Path(__file__).resolve(),"--plan",path.resolve(),"--game",str(i)]
                execution=parallel.run_logged(command,folder,lane,timeout=plan["maxGameSeconds"],slot_fd=fd)
                result=folder/"game/summary.json"
                return dict(index=i,ok=execution["returncode"]==0 and (folder/"game/reply-audit.json").is_file(),
                            game=read(result) if result.is_file() else None)
            def publish(r):
                with (out/"attempts.jsonl").open("a") as stream:stream.write(json.dumps(r)+"\n")
                if r.get("game"):
                    g=r["game"];s=stages[g["stage"]+"-"+g["arm"]+"-"+g["opponent"]]
                    s["games"]+=1;s["points"]+=g["score"] or 0;s["failures"]+=int(bool(g["failure"]) or not r["ok"])
                    s["cleanAudits"]+=int(r["ok"])
                progress("playing "+stage)
            rows=[]
            for stage in ("safety","population"):
                indices=[i for i,g in enumerate(plan["games"]) if g["stage"]==stage]
                for i in indices:
                    g=plan["games"][i];k=stage+"-"+g["arm"]+"-"+g["opponent"]
                    stages.setdefault(k,dict(games=0,expectedGames=0,points=0,failures=0,cleanAudits=0))["expectedGames"]+=1
                progress("starting "+stage)
                completed=schedule(indices,lanes[:len(indices)],run,publish)
                assert len(completed)==len(indices) and all(r["ok"] and not r["game"]["failure"] for r in completed),"Inspect preserved games before another experiment"
                rows.extend(r["game"] for r in completed)
            counts=Counter((r["arm"],r["opponent"],r["seed"],r["color"]) for r in rows if r["stage"]=="population")
            assert len(counts)==96 and set(counts.values())=={1}
            totals={};paired={}
            for op in plan["opponents"]:
                scores={arm:{(r["seed"],r["color"]):r["score"] for r in rows if r["arm"]==arm and r["stage"]=="population" and r["opponent"]==op} for arm in ("release","replies")}
                assert scores["release"].keys()==scores["replies"].keys() and len(scores["release"])==24
                totals[op]={a:sum(v.values()) for a,v in scores.items()}
                paired[op]={str(s):sum(scores["replies"][s,c]-scores["release"][s,c] for c in ("white","black")) for s,c in scores["release"]}
            startup=audit_startups(sorted(out.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
            assert startup["initializations"]==2*len(rows)
            save(out/"startup-audit.json",startup);verify()
            save(out/"review.json",dict(pointsOutOf24=totals,pairedDifferences=paired,forfeits=0,completedGames=len(rows),
                eligible=all(v["replies"]>=15 and v["replies"]>v["release"] for v in totals.values()),package=receipt["archive"]))
            progress("completed")
        except BaseException as e:
            save(out/"failure.json",dict(error=repr(e),diagnostics=getattr(e,"private_diagnostics","")))
            progress("stopped for review");raise


if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--plan",required=True,type=Path);cli.add_argument("--game",type=int)
    args=cli.parse_args();plan=read(args.plan)
    if args.game is None:study(plan,args.plan)
    else:game(plan,args.game)

