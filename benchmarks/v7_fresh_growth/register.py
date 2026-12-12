"""Seal common openings, playing-source pins and the comparison before the first game."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as screen
from benchmarks.v7_fresh_growth.build import HERE, PARENT, ROOT

JOB="sketch5-v7-fresh128-growth-150-2026-11-23-v1"
TARGET=screen.PLANS/(JOB+".json")


def register():
    plan=json.loads(screen.TARGET.read_bytes())
    for f in [*PARENT.joinpath("sources").iterdir(), PARENT/"build.json"]:
        if f.is_file():
            plan["remoteHashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    for f in [*HERE.glob("*.py"), HERE/"private.json",HERE/"window.inc",HERE.parent/"v7_fresh_grid/depth_metrics.inc"]:
        plan["hashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    first=4179230001
    lines=[]
    with patch.object(screen,"TARGET",TARGET):
        for offset in range(3):
            for line in screen.fresh_openings(first-1000+offset):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=25
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_fresh_growth/study.py",
        openings=lines[:25],firstSeed=first,openingSeed=first-1000,probeSeed=first+300001,
        bootstrapSeed=first+400002,floors=[128],modes=["ordinary","refine","joint"],
        question="Does keeping both expanders running with the solver during one extra second improve the 128-fresh-board challenger?",
        design="150 games at 180+2 against submitted v7. Three 50-game arms use the same 25 fresh openings and matched seat seeds with colors swapped. All challengers use the same instrumented Linux binary, faster updater and 128 fresh-board refill.",
        intervention="FOGITOS_EXACT_BELIEF=1, FOGITOS_FRESH_FLOOR=128, FOGITOS_FRESH_DEPTH_AUDIT=1; FOGITOS_FRESH_GROWTH=ordinary, refine or joint. Ordinary uses the original clock. Refine and joint share the same additional solver window after construction, up to 1 second. Only joint keeps the ordinary expansion workers exploring throughout it. The existing settlement window is unchanged. No iteration, node, reply or depth quota. Grant = clamp((deadline minus ordinary loop end minus ordinary settlement minus 20 seconds)/20,0,1); skip grants below 25 ms, forced prefixes, single-action roots and fixed-work searches.",
        qualification="Before games verify source pins, fixed-work equivalence, evidence of post-cutoff worker publications only in joint, low/tapered clock and inherited lane/isolation/UCI checks. Read only authentic actor-private views for mechanics. All three use the same depth counters after move selection.",
        interpretation="Report per-arm paired opening-block 95% intervals and joint minus refine (primary equal-time contrast) and joint minus ordinary. Report worker expansions beyond the cutoff, total expansions, completed passes, fresh roots with a searched reply to the chosen move, clock and fallback use. Only nominate joint after all 150 games if it scores at least 30/50 with its lower paired bound above 50%, outscores both controls, activates and all arms have zero forfeits. Full-game clock outcomes count. Freeze and independently confirm any nominee before release. No rerolls, no interim selection.")
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
