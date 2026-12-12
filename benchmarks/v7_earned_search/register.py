"""Seal the matched opening schedule and timing evidence before qualification."""
import json
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v7_fresh_growth.build import sha
from benchmarks.v7_earned_search.build import HERE, PARENT, ROOT
from benchmarks.v7_earned_search.calibrate import calibrate, SOURCE

JOB="sketch5-v7-earned-search-400-2026-11-23-v1"
TARGET=openings.PLANS/(JOB+".json")
FIRST=4229230001


def register():
    base=openings.PLANS/"sketch5-v7-origin-search-300-2026-11-23-v1.json"
    plan=json.loads(base.read_bytes())
    evidence=calibrate()
    plan["remoteHashes"].update(evidence["sourceHashes"])
    for path in (PARENT/"brain",SOURCE/"protocol.json"):
        plan["remoteHashes"][str(path.relative_to(ROOT))]=sha(path)
    for path in HERE.iterdir():
        if path.suffix in {".py",".inc",".cpp",".hpp"}:
            plan["hashes"][str(path.relative_to(ROOT))]=sha(path)
    lines=[]
    with patch.object(openings,"TARGET",TARGET):
        for offset in range(5):
            for line in openings.fresh_openings(FIRST-1000+offset):
                if line not in lines:
                    lines.append(line)
    assert len(lines)>=50
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_earned_search/study.py",
        modes=["off","immediate","gated","directed"],floors=[128],openings=lines[:50],
        firstSeed=FIRST,openingSeed=FIRST-1000,probeSeed=FIRST+300001,bootstrapSeed=FIRST+400002,
        calibration=evidence,
        question="Does spending measured belief-update savings to resolve uncertainty about the intended move improve terminal points?",
        design="Four 100-game arms against frozen submitted v7, on identical 50 newly drawn four-ply opening blocks in both colors. Identical candidate executable, faster exact updater, floor of 128 fresh replacements on carry, 180+2. Off saves the time. Immediate buys generic search when funded. Gated and directed screen the same two moves with the same funding and trigger. Gated buys ordinary search. Directed reassigns one worker to examine both moves and the most probable private reply on sampled boards before reverting to ordinary expansion. Screening, worker joins and solving are charged to each live clock. Actual spending can differ.",
        intervention="The account credits successful large enemy updates only, excluding forced prefixes, fixed-work and recovery. At least one million generated successors and 250 ms actual update time. Estimate frozen cost with minimum calibrated ns per successor for retained density at least 10% (or overflow) versus the sparse case. Deposit positive predicted saving capped at 25% of actual update time. Spend at most one second with 20 seconds protected past the search hard cutoff calculation and at least 100 ms in credit. Cap the independent-panel comparison at 50 ms or one quarter of the allowance. Copy the final policy draw to determine the actual intended move and use the highest-utility alternative. Each panel draws 16 weighted roots with replacement. Gate requires panel mean gaps in opposite directions beyond 0.01. Examine both actions alternating order and sign of board margin. Ordinary CFR and the second worker continue. Log panel origins, productive targeted work, move changes, deposits and all elapsed charges.",
        qualification="Verify sealed sources, old/new ordered belief signatures on calibration trajectories, positive held-out credit bounded by measured savings, ledger and two-panel native checks, default-off and no-credit fixed-work parity on a private decision, Linux startup and isolation. Stop for a failed audit. Count every game and forfeit, with no rerolls.",
        interpretation="Score complete 400 before selection. To nominate directed for independent replication require at least 15 points in first 12 balanced blocks and 60/100 overall, opening-block paired 95% lower bound above 50% vs v7 and above zero versus gated generic spend, positive directed minus off and productive directed search, zero forfeits for all arms. Report the four scores, costs, exposure, color splits and paired intervals. Fresh confirmation and field checks required for checkpoint. A sparse or missed trigger limits interpretation.")
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes())==plan
    else:
        with TARGET.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")


if __name__=="__main__":
    register()
