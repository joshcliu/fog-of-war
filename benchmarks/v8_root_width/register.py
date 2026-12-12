"""Seal two root-allocation variants on 100 new matched openings."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v8-root-width-time-800-2026-11-25-v1"
AFTER = "sketch5-v8-black-weight-replication-2026-11-25-v1"
TARGET = openings.PLANS / (JOB + ".json")
PARENT = openings.PLANS / "sketch5-v7-fresh128-confirm-400-2026-11-23-v1.json"


def register():
    if TARGET.exists():
        raise FileExistsError(TARGET)
    parent = json.loads(PARENT.read_bytes())
    plan = {k:parent[k] for k in ("release","frozenExperiment","stockfish","modelPython","reserveBrain",
        "resources","previousStudy","hashes","remoteHashes","clock","opponents","readinessAttempts",
        "startupFailureHold","operations")}
    for file in [PARENT,ROOT/"scripts/remote_compute.py",*sorted(HERE.glob("*.py")),ROOT/"benchmarks/v7_fresh_growth/private.json",
                 ROOT/"benchmarks/v7_fresh_grid/depth_metrics.inc",ROOT/"benchmarks/v7_fresh_growth/window.inc"]:
        plan["hashes"][str(file.relative_to(ROOT))] = hashlib.sha256(file.read_bytes()).hexdigest()
    seed = 812000013
    lines = []
    with patch.object(openings,"TARGET",TARGET):
        batch = 0
        while len(lines)<100:
            for line in openings.fresh_openings(seed+batch):
                if line not in lines:
                    lines.append(line)
            batch+=1
    plan.update(id=JOB,after=AFTER,output="results/"+JOB,runner="benchmarks/v8_root_width/study.py",
        openingSeed=seed,firstSeed=812120011,probeSeed=812290013,bootstrapSeed=812290019,
        openings=lines[:100],variants={name:dict(target=256,extra=extra,window=window) for name,extra,window in (
            ("wide1",0,1),("wide2",0,2),("extra1",128,1),("extra2",128,2))},
        contrasts=dict(timeAt256=["wide2","wide1"],timeWithExtra128=["extra2","extra1"],
                       boardsAt1s=["extra1","wide1"],boardsAt2s=["extra2","wide2"]),
        interactionOrder=["wide1","wide2","extra1","extra2"],
        design="Each arm uses the faster exact v7 belief engine, tactical sampler, unmodified tree carry, hard deadline and 180+2. Cross a target of 256 with or without 128 extra fresh boards with one or two seconds of joint solving and expansion. Each arm plays 200 games against submitted v7 on the same 100 fresh four-ply openings in both colors with the same seat seeds across arms. Shuffle all 800 fixtures. Qualification uses archived private observations outside the scored panel, verifies fixed-work flags, expansion publications in the additional window, low-bank suppression and default-off parity in both colors.",
        intervention="The v7 convention counts on-history carried paths toward the target (including different histories on the same board). Keep all carried paths. The first arm requests max(0,min(belief size,256)-on-history carried paths) fresh boards. The second adds 128 to that request on every search, including a cold start, subject to remaining compatible distinct boards. Use one draw from the same v7 reservoir and exclude already represented boards. Record distinct represented boards as well as paths. A terminal, standby or prefix action is not a measured search decision.",
        timing="The 1s arm retains the v7 window, including the tactical sampler debit. The 2s arm uses the previously tested joint extension of up to one second for the solver and both expansion workers after construction. The existing clock taper reserves about 20s and grants the full extra second with roughly 40s of headroom. Fixed-round and forced single-action decisions receive no extra allowance. Both variants preserve construction, settlement and the playing deadline.",
        analysis="Report all 200 games per cell with wins, draws, losses, points by color, forfeits and search diagnostics. Use 20,000 bootstrap resamples of complete two-color opening blocks for each score, time effect at each width, width effect at each time and their interaction. Report expansions per completed search, publications begun in the extra window, actual distinct roots, construction time, solver iterations, fresh-root reply depth and emergency moves. Intervals are descriptive. No interim selection or replaying losses. At least 120/200, paired score lower bound above 50%, realized activation and zero forfeits qualifies an arm for independent replication.")
    with TARGET.open("x") as f:
        json.dump(plan,f,indent=2)
        f.write("\n")
    print(TARGET)


if __name__=="__main__":
    register()
