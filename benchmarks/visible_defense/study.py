"""Run private-view oracle, wire, safety, direct and population comparisons under one compute lock."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

if __name__ == "__main__":
    os.environ.update(OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.continual_search.startup_admission import audit as startup_audit
from benchmarks.correction_returns.study import roster_pins
from benchmarks.guard_monotonic_games import run as parallel
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.submission_composition.study import read,save,sha,unpack
from benchmarks.visible_defense.build import build
from benchmarks.visible_defense.native import ARCHIVE


def activation(rows, arm):
    if arm != "visible":
        return prior_activation(rows, arm)
    total = Counter()
    for row in rows:
        assert row["error"] is None and "learnedLeaves" not in row
        assert row["opponentSlip"]["errorProbability"] == .125
        reply = row["visibleReplies"]
        assert 0 <= reply["filtered"] <= reply["menus"] and reply["missing"] == 0
        total.update(reply)
        total["slipVisits"] += row["opponentSlip"]["changedSetVisits"]
        total["emergencies"] += row["source"] == "emergency"
        total["emptyBelief"] += row["currentWorlds"] == 0
        total["decisions"] += 1
    assert total["decisions"] and total["menus"]
    return dict(total)


prior_activation = prior.activation


def summary(rows):
    cells = {}
    for g in rows:
        if g["stage"] == "population":
            key = g["arm"]+"/"+g["opponent"]
            cell = cells.setdefault(key,{})
            pair = (g["seed"],g["color"])
            assert pair not in cell and g["score"] in (0,.5,1)
            cell[pair] = g["score"]
    opponents = ("frozen","auxiliary","misty-opening")
    diffs = {}
    for op in opponents:
        v = cells["visible/"+op]
        control = cells[("slip/" if op=="frozen" else "release/")+op]
        assert v.keys()==control.keys() and len(v)==24
        seeds = sorted({seed for seed,side in v})
        assert len(seeds)==12
        diffs[op] = [sum(v[s,c]-control[s,c] for c in ("white","black")) for s in seeds]
    points = {k:sum(v.values()) for k,v in cells.items()}
    passed = (points["visible/frozen"]>=15 and sum(diffs["frozen"])>0
              and all(points["visible/"+op]>=12 for op in opponents[1:])
              and sum(sum(diffs[op]) for op in opponents[1:])>=0)
    return dict(pointsOutOf24=points, pairedDifferences=diffs,eligibleForConfirmation=passed)


def study(plan,path):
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
            arms = ["visible",*plan["archives"]]
            for arm in arms: (out/arm).mkdir()
            for arm,n in plan["archives"].items(): unpack(ROOT/n,out/arm/"package",pins[n])
            receipt=build(plan,out)
            for arm in arms:
                package=out/arm/"package"
                manifest=read(package/"package-manifest.json")
                for n,info in manifest["files"].items():
                    pins[str((package/n).relative_to(ROOT))]=info["sha256"]
                pins[str((package/"package-manifest.json").relative_to(ROOT))]=sha(package/"package-manifest.json")
            pins[str((out/ARCHIVE).relative_to(ROOT))]=receipt["archive"]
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
                cmd=[ROOT/plan["python"],"-B",Path(__file__).resolve(),"--plan",path,"--game",str(i)]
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
            save(out/"review.json",dict(**summary(rows),games=len(rows),failures=0,archive=receipt["archive"]))
            progress("completed")
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error)))
            progress("stopped for review")
            raise


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--plan",required=True,type=Path)
    cli.add_argument("--game",type=int)
    args=cli.parse_args()
    plan=read(args.plan)
    if args.game is None:
        study(plan,args.plan.resolve())
    else:
        with patch.object(prior,"activation",activation):
            prior.game(plan,args.game)
