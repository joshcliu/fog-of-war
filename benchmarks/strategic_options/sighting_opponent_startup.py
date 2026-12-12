"""Check the frozen historical opponent startup environment with paired official handshakes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import Bot, BotFailure
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.correction_returns.study import roster_pins
from benchmarks.misty_goal_roster.opponents import command_root
from benchmarks.misty_validation.contracts import command_for
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-sighting-opponent-readiness-2026-11-17-v1"
PARENT = "benchmarks/plans/sketch5-sighting-recovery-player-2026-11-17-rc1.json"
WRAPPER = "benchmarks/misty_thp/launch.py"


def register():
    base = read(ROOT/PARENT)
    roster = read(ROOT/base["rosterPlan"])
    aux = roster["bots"]["auxiliary"]
    historical = {n:h for n,h in aux["runtimePins"].items() if "/reference/assets/" in n}
    historical.update({roster["manifest"]:roster["bots"]["misty-resolve"]["runtimeManifestSha256"]})
    plan = dict(id=ID,output="results/"+ID,runner=str(Path(__file__).resolve().relative_to(ROOT)),
        python=base["python"],rosterPlan=base["rosterPlan"],resources=base["resources"],seed=875171000,
        registeredAt=datetime.now(timezone.utc).isoformat(),hashes={**base["hashes"],WRAPPER:sha(ROOT/WRAPPER),PARENT:sha(ROOT/PARENT),
        str(Path(__file__).resolve().relative_to(ROOT)):sha(Path(__file__))},remoteHashes=historical,
        design="Operational handshakes only. Four disjoint lanes, eight paired seeds per historical opponent and both colors. Interleave default and process-local THP-disabled launches on the same lane, same seed and original 15-second referee handshake. Count every failure, no retries or games. Require 8/8 successful disabled starts for each opponent before reusing that setup in a fresh study. No candidate or default changes.")
    with (ROOT/"benchmarks/plans"/(ID+".json")).open("x") as f:
        json.dump(plan,f,indent=2);f.write("\n")


def run_lane(payload):
    plan, lane_index, cores = payload
    os.sched_setaffinity(0,set(cores))
    roster = read(ROOT/plan["rosterPlan"])
    manifest = read(ROOT/roster["manifest"])
    rows = []
    for j in range(4):
        for role, opponent in enumerate(("auxiliary","misty-resolve")):
            # Two paired seeds per lane per opponent.
            if (j+lane_index)%2 != role: continue
            pair = 2*lane_index+j//2
            seed = plan["seed"]+100*role+pair
            for off in ([False,True] if pair%2==0 else [True,False]):
                path = ROOT/plan["output"]/f"{opponent}-{pair}-{int(off)}"
                path.mkdir(exist_ok=False)
                spec = roster["bots"][opponent]
                cmd = command_for(command_root(roster,opponent,spec),spec,manifest,seed,path/"metrics.jsonl")
                args = [str(ROOT/plan["python"]),str(ROOT/WRAPPER),"--mode","off" if off else "default","--",*cmd]
                started = monotonic()
                try:
                    bot = Bot(args,pair%2==0,180,2)
                except BotFailure as error:
                    row = dict(ready=False,seconds=monotonic()-started,error=str(error),detail=str(getattr(error,"private_diagnostics",""))[-1500:])
                else:
                    row = dict(ready=True,seconds=monotonic()-started)
                    bot.close()
                row.update(opponent=opponent,pair=pair,seed=seed,off=off,
                           color="white" if pair%2==0 else "black",cores=cores,command=args)
                save(path/"receipt.json",row)
                rows.append(row)
    return rows


def run(plan):
    with compute_slot(ID):
        out = ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        try:
            pins = {**roster_pins(plan),**plan["hashes"],**plan["remoteHashes"]}
            for n,h in pins.items(): assert sha(ROOT/n)==h,n
            hw = hardware(plan["resources"],4)
            save(out/"hardware.json",hw)
            assert len(hw["lanes"])>=4
            with ProcessPoolExecutor(4) as pool:
                rows = [row for group in pool.map(run_lane,[(plan,i,l) for i,l in enumerate(hw["lanes"][:4])]) for row in group]
            cells = {}
            for op in ("auxiliary","misty-resolve"):
                for off in (False,True):
                    sub = [r for r in rows if (r["opponent"],r["off"])==(op,off)]
                    assert {r["pair"] for r in sub} == set(range(8)) and len(sub)==8
                    cells[op+("/disabled" if off else "/default")]=dict(ready=sum(r["ready"] for r in sub),
                                                            total=len(sub),medianSeconds=median(r["seconds"] for r in sub))
            for n,h in pins.items(): assert sha(ROOT/n)==h,n
            save(out/"review.json",dict(cells=cells,passed=all(cells[o+"/disabled"]["ready"]==8 for o in ("auxiliary","misty-resolve"))))
        except BaseException as error:
            save(out/"failure.json",dict(error=repr(error)));raise


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--register",action="store_true");ap.add_argument("--plan",type=Path)
    args=ap.parse_args()
    if args.register:
        with compute_slot("register paired historical opponent startup checks"):
            register()
    else:
        run(read(args.plan))

