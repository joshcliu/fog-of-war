"""Freeze the five-arm future-opening cohort before play."""
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_search_work import register as timing

JOB="sketch5-v7-search-combo-500-2026-11-23-v1"
TARGET=openings.PLANS/(JOB+".json")


def protocol():
    plan=json.loads(timing.TARGET.read_bytes())
    screen=ROOT/plan["output"]
    build=json.loads((screen/"build.json").read_bytes())
    assert json.loads((screen/"result.json").read_bytes())["exploratoryNominee"]=="refine-250"
    for name in ("brain","build.json","result.json","protocol.json"):
        path=screen/name
        plan["remoteHashes"][str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    assert plan["remoteHashes"][str((screen/"brain").relative_to(ROOT))]==build["brain"]
    for name,digest in build["sources"].items():
        plan["remoteHashes"][str((screen/"sources"/name).relative_to(ROOT))]=digest
    for name in ("combined.inc","study.py","mechanics.py","register.py"):
        path=HERE/name
        plan["hashes"][str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    for obsolete in ("methods","extraMs"):
        del plan[obsolete]
    seed=4117615401
    lines=[]
    with patch.object(openings,"TARGET",TARGET):
        batch=0
        while len(lines)<50:
            for line in openings.fresh_openings(seed+batch):
                if line not in lines:
                    lines.append(line)
            batch+=1
    plan.update(id=JOB,timingScreen=plan["output"],output="results/"+JOB,runner="benchmarks/v7_search_combo/study.py",
                openingSeed=seed,openings=lines[:50],firstSeed=4117630001,probeSeed=4117870101,bootstrapSeed=4117870401,
                settings=[["refine",250],["refine",500],["reply",2000],["combo",2250],["combo",2500]],
                primary="refine-250",pairedContrasts=[["combo-2250","reply-2000"],["combo-2250","refine-250"],
                       ["combo-2500","reply-2000"],["combo-2500","refine-500"],["combo-2500","combo-2250"]],
                question="Does the nominated 250 ms refinement repeat against submitted v7, and do either extra solver tails improve the two-second reply policy?",
                design="Five prespecified settings play 100 games apiece on the same 50 new four-ply openings, with matched seat seeds and both colors. Frozen submitted v7 always opposes the candidate. 180+2; shuffle the full 500-game schedule over up to 40 disjoint CPU lanes. All candidates retain the screened faster updater, original tactical roots, carry and baseline search. Use the archived timing-screen binary for the three standalone policies.",
                intervention="With ample clock the two combined arms run the screened two-second reply phase (up to two thirds for expansion; balance for solver passes), then an extra 250 or 500 ms of pure solver refinement. Both share one grant capped at (seconds to hard deadline minus 20)/20, divided in proportion to the phase sizes. An overrun comes out of the remaining total. Preserve the original clock reserve, prefixes and single-action bypass. The combined arms have larger nominal time budgets; measure actual seconds and phase activation.",
                interpretation="Primary fresh confirmation is the prior sole nominee, refine-250. Require >=60/100, an opening-pair bootstrap 95% score interval strictly above .50 at the lower endpoint, actual activation, both seats forfeit-free and clean audits. Evaluate the two standalone secondary repeats and two novel combinations separately, with the same descriptive threshold. Predeclare five opening-paired contrasts against each component and across tail lengths; label all secondary intervals unadjusted. Stop after 500; no interim selection, pooling, rerolls or automatic release. A secondary winner needs independent confirmation. Other opponents and replication precede a default change.",
                preflight="Verify screen executable, source and model hashes; repeat fixed-work dormant parity on both colors, private replay for high, tapered and low clocks, lane isolation checks, and UCI readiness before games. Audit expenditures, completed passes and nodes, fallbacks, real clocks and all forfeits. Preserve worker or clock failures for review.")
    return plan


if __name__=="__main__":
    plan=protocol()
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")
