"""Run standalone Linux checkpoint games with one pinned roster and shared startup slots."""
from datetime import datetime, timezone
import json
import os
import time
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.correction_returns.study import roster_pins
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import ROOT, read, save, sha, unpack


def run(plan, path, candidate, archive_name, build, summarize):
    out=ROOT/plan["output"]
    with compute_slot(plan["id"]) as lock:
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        stages = {}
        def progress(status):
            tmp=out/"progress.tmp"
            tmp.write_text(json.dumps(dict(status=status,checkedAt=datetime.now(timezone.utc).isoformat(),stages=stages)))
            tmp.replace(out/"progress.json")
        try:
            pins={**roster_pins(plan),**plan["hashes"],**plan["remoteHashes"]}
            def verify():
                for n,h in pins.items(): assert sha(ROOT/n)==h,n
            verify()
            progress("building and checking both expansion paths")
            arms = [candidate,*plan["archives"]]
            for arm in arms: (out/arm).mkdir()
            for arm,n in plan["archives"].items(): unpack(ROOT/n,out/arm/"package",pins[n])
            receipt=build(plan,out)
            for arm in arms:
                package=out/arm/"package"
                manifest=read(package/"package-manifest.json")
                for n,info in manifest["files"].items():
                    pins[str((package/n).relative_to(ROOT))]=info["sha256"]
                pins[str((package/"package-manifest.json").relative_to(ROOT))]=sha(package/"package-manifest.json")
            pins[str((out/archive_name).relative_to(ROOT))]=receipt["archive"]
            save(out/"pins.json",pins)
            roster=read(ROOT/plan["rosterPlan"])
            roster["bots"]["frozen"]=dict(roster["bots"]["candidate"],usePackagedRelease=True,label=plan["labels"]["release"])
            save(out/"roster.json",roster)
            hw=hardware(plan["resources"],plan["resources"]["maximumWorkers"])
            lanes=parallel.LANES=hw["lanes"]
            save(out/"hardware.json",hw)
            os.sched_setaffinity(0,{c for lane in lanes for c in lane})
            slots=out/"startup-slots"
            slots.mkdir()
            for j in range(plan["resources"]["startupSlots"]): (slots/str(j)).touch()
            for arm in arms: (out/arm/"startup-slots").symlink_to(slots,target_is_directory=True)
            started=time.monotonic()
            def run(i,lane):
                g=plan["games"][i]
                folder=out/g["arm"]/g["id"]
                assert time.monotonic()-started < plan["wallSeconds"]-plan["maxGameSeconds"]
                cmd=[ROOT/plan["python"],"-B",ROOT/plan["runner"],"--plan",path,"--game",str(i)]
                proc=parallel.run_logged(cmd,folder,lane,timeout=plan["maxGameSeconds"],slot_fd=lock)
                p=folder/"game/summary.json"
                row=read(p) if p.is_file() else None
                return dict(index=i,game=row,ok=bool(row and not row["failure"] and proc["returncode"]==0
                                                     and (folder/"game/activation.json").is_file()))
            def publish(result):
                with (out/"attempts.jsonl").open("a") as f: f.write(json.dumps(result)+"\n")
                g=plan["games"][result.get("index",result.get("spec"))]
                key="/".join(g[k] for k in ("stage","arm","opponent"))
                cell=stages.setdefault(key,dict(games=0,points=0.,failures=0))
                row=result.get("game")
                cell["games"]+=int(row is not None)
                cell["points"]+=(row or {}).get("score") or 0.
                cell["failures"]+=int(not result["ok"])
                progress("playing "+g["stage"])
            rows=[]
            for stage in ("safety","population"):
                indices=[i for i,g in enumerate(plan["games"]) if g["stage"]==stage]
                progress("starting "+stage)
                batch=schedule(indices,lanes[:len(indices)],run,publish)
                assert len(batch)==len(indices) and all(r["ok"] for r in batch),"inspect recorded failures"
                rows.extend(r["game"] for r in batch)
            audit=startup_audit(sorted(out.glob("*/*/game/startup-admission.jsonl")),plan["resources"]["startupSlots"])
            assert audit["initializations"]==2*len(rows)
            verify()
            save(out/"startup-audit.json",audit)
            save(out/"review.json",dict(**summarize(rows),games=len(rows),failures=0,archive=receipt["archive"]))
            progress("completed")
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error)))
            progress("stopped for review")
            raise
