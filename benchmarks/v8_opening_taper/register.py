"""Seal the dynamic clock policy, frozen comparator, and untouched starts."""
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_opening_taper.build import ROOT,HERE,census

JOB = "sketch5-v8-opening-bank-taper-400-2026-11-26-v1"
PARENT = "sketch5-v8-uncapped-opening-eight-2026-11-26-v1"
AFTER = "sketch5-v8-seat-memory-400-2026-11-26-v1"


def register():
    source=starts.PLANS/(PARENT+".json")
    target=starts.PLANS/(JOB+".json")
    plan=json.loads(source.read_bytes())
    for f in [source,*sorted(f for f in HERE.iterdir() if f.suffix in (".py",".inc"))]:
        plan["hashes"][str(f.relative_to(ROOT))]=census.wide.grid.engine.digest(f)
    for key in ("variants","timing","control","method","measurement","preflight","gate"):
        plan.pop(key,None)
    lines=[]
    with patch.object(starts,"TARGET",target):
        seed=986140067
        while len(lines)<50:
            for line in starts.fresh_openings(seed):
                if line not in lines and len(lines)<50:
                    lines.append(line)
            seed+=1
    plan.update(id=JOB,output="results/"+JOB,runner=str((HERE/"study.py").relative_to(ROOT)),
        queuedAfter=AFTER,firstSeed=986810071,probeSeed=986720073,bootstrapSeed=986720077,openingSeed=986140067,
        openings=[o for line in lines for o in ([],line)],
        hypothesis="The full census still predicts replies on own move eight, and its median bank after eight was 159s. A continuous price for opening coverage can extend that advantage to later affordable turns and release time on expensive ones. Preparation is useful only if terminal scores improve.",
        design="Each arm plays 200 games against the submitted v7 binary at 180+2: both seats on 50 fresh natural-start seeds and 50 previously unused four-ply/seed blocks. Seat RNGs fixed across policies and balanced within each start stratum. Interleave all 400 games on up to 40 isolated lanes. No direct candidate-vs-candidate matches. No private-history modeling or depth-folding treatment.",
        baseline="Original uncapped eight-own-turn census followed by ordinary 256. Retain the original rules and build from the same sealed source. Both arms log previously prepared actual replies on all free turns; extra telemetry can affect timing in both arms.",
        method="Candidate has no own-move-number test on free searches. B is seconds still spendable after the belief update and existing hard supervisor reserve; q=min(B/180,1). Allow up to .5*B*q seconds from the beginning of search to broaden the root set. Attempt the census when this budget can pay for min(256,number of boards) expansions at the estimated cost (initially .002s/board, 50% moving average of observed fresh-root expansion cost). Eligible turns keep all carried histories, shuffle missing compatible boards without replacement, and stop adding after a completed root at budget or memory pressure; always establish a usable root. Use ordinary tactical refill toward 256 if breadth is unaffordable. Fresh census roots have the inherited unit mass; the stopping count can depend on board evaluation cost. All plies use the original full belief updater and game bank. This is an allocation on root search, not a time limit on the belief update. Harvest, registration and a single in-flight expansion can exceed the target.",
        timing="After construction aim for 1+3q seconds of refinement, limited to 45% of the remaining spendable time and the native publish guard. The opening preparation slice decays from .60s to zero with q. Actual time may run longer during settlement. Save all completed roots at the soft broadening stop and solve over them; inherited hard clock, memory and fallback paths remain. No extra bank floor and no minimum saved for later turns beyond the existing supervisor guard.",
        preflight="Verify all pinned assets and the frozen opponent, default-off Linux parity and lane isolation. On logged private histories check move nine still covers >256 boards with a full bank, move eight with a tight wallet retains a nonempty partial root set and completes solver iterations, and a six-second Black bank takes the tactical refill. Negative evidence and failures preserved.",
        measurement="Primary is terminal points per arm and paired taper-minus-eight difference. Bootstrap 100 two-color seed blocks 20,000 times stratified by natural versus prescribed starts. Count actual next moves represented below an evaluated reply branch, all returns including missing telemetry as misses. Report turns 1-8, 9-16 and 17+, coverage, partial stops reaching solver, clock charged, under-30/10/5-second games and points, fallback and either-seat forfeits. Low-bank scores are descriptive, conditional on reaching those positions.",
        gate="Report all outcomes and keep the candidate experimental. Nominate only if >=120/200 vs v7, score lower 95% bound >50%, paired lower 95% advantage over the eight-turn policy >0, zero forfeits in both arms, actual above-256 coverage on moves 9-16 and recorded soft stops reaching the solver. Fresh independent replication before any submission decision.",
        stopping="Complete all admitted games. Inherited resource, provenance and startup holds stop admissions on error. Preserve every partial result. No duplicate runs or seed substitution.")
    if target.exists():
        assert json.loads(target.read_bytes())==plan
    else:
        with target.open("x") as f:
            json.dump(plan,f,indent=2)
            f.write("\n")

if __name__=="__main__":
    register()
