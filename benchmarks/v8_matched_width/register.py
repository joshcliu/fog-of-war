"""Freeze the matched-width decision study before observing any field outcomes."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_wide_checkpoint import package

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/"benchmarks/plans"
JOB="sketch5-v8-matched-width-decisions-2026-11-27-v1"


def register():
    parent=PLANS/"sketch5-v8-wide-deep-opening-forks-2026-11-26-v1.json"
    old=json.loads(parent.read_bytes())
    p={k:old[k] for k in ("clock","frozenExperiment","opponent","stockfish","modelPython","release","example",
                           "baseLaboratory","hashes","remoteHashes","resources")}
    for file in [parent,*sorted(HERE.glob("*.py")),ROOT/"benchmarks/v8_wide_deep_forks/lanes.py",
                 ROOT/"benchmarks/v8_wide_checkpoint/package.py",ROOT/"benchmarks/v6_tactical_sampler/verify_release.py"]:
        p["hashes"][str(file.relative_to(ROOT))]=hashlib.sha256(file.read_bytes()).hexdigest()
    src={k:str(v.relative_to(ROOT)) for k,v in package.SOURCES.items()}
    workers={k:str(v.relative_to(ROOT)) for k,v in package.WORKERS.items()}
    for side, folder in package.SOURCES.items():
        for f in folder.iterdir():
            if f.is_file():
                p["remoteHashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
        p["remoteHashes"][workers[side]]=package.EXPECTED[side]
    openings=list(dict.fromkeys(tuple(op) for seed in (2391703011,2391706013) for op in fresh_openings(seed)))
    assert len(openings)>=16
    p.update(id=JOB,output="results/"+JOB,runner="benchmarks/v8_matched_width/study.py",
        sourcesBySide=src,archivedWorkers=workers,bootstrapSeed=2391708011,qualificationSeed=2391708947,
        origins=[dict(block=i,side=s,turn=(6,10,14,18)[(i//2)%4],seed=2391700001+4096*i,
                      opening=list(openings[i//2]) if i%2 else []) for i in range(32) for s in (0,1)],
        hypothesis="At equal solver updates, increasing the fresh refill target can change a single move enough to affect its terminal game value.",
        design="64 prespecified opportunities on 32 two-color opening blocks, half natural and half fresh four-ply prefixes. Own decisions 6, 10, 14 and 18 balanced across strata. Timed RC4 versus forkable submitted v7, 180+2. Use each RC4 seat's original sources and private observations. Snapshot the focal primary before it consumes this turn. Each diagnostic receives the same private input, carried native memory, clock, RNG and model. All carry survives. Fill toward either 32 or 256 actual-history roots, zero extra. Record carry signature and actual roots.",
        work="64 full regret updates (54 main with two serial expansion attempts each, then 10 settlement). No voluntary elapsed-time cutoff or 120ms sampler cutoff in either probe. 900s watchdog is an infrastructure failure, never a partial policy. Coupled final policy draw. The timed White sighting worker does not operate on the serial diagnostic turn. Eligibility requires a live quiescent pair and an ordinary completed common search. Time forfeits are counted. Archive private intervention metrics and referee replays separately.",
        tails="On disagreements only, override the common timed RC4 action with each probe's move, then play to terminal vs frozen v7. Same RC4 postdecision tree in both continuations, same postdecision clock including increment, same future RNG seeds. Randomized probe and tail order. After the fork RC4 resumes ordinary timed settings. Agreements have exactly zero action contrast by construction. This tests action choice at equal completed updates, not match strength or the cost of maintaining a different width policy.",
        gates="Preflight requires fixed-work parity for both RC4 seats and the v7 opponent, identical snapshot signatures and same-width repeat outcomes at each reference position, and at least one actual increase in root count. Every nonempty probe must finish 64 updates with no sampler expiry. Abort new admissions on infrastructure errors, never impute a missing failed trial.",
        primary="Wide minus narrow terminal points per scheduled opportunity. Count agreements and predeclared exclusions at zero contrast. Report points among disagreements by color, all forfeits and outcome transitions. Use a stratified two-color opening-block bootstrap with 10000 draws. Require >=48 eligible, >=12 disagreements, zero forfeits and 95% interval excluding zero before calling a direction. No checkpoint promotion.")
    with (PLANS/(JOB+".json")).open("x") as stream:
        json.dump(p,stream,indent=2)
        stream.write("\n")


if __name__=="__main__":
    register()
