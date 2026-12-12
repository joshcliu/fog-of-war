"""Preregister the extra equilibrium passes with v7 and RC4 frozen."""
import hashlib
import json
from pathlib import Path
from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/"benchmarks/plans"
JOB="sketch5-v8-rc4-solver-updates-2026-11-27-v1"

def register():
    parent=PLANS/"sketch5-v8-wide-sighting-checkpoint-2026-11-27-v1.json"
    old=json.loads(parent.read_bytes())
    p={k:old[k] for k in ("clock","opponents","release","candidateSha","modelPython","stockfish","frozenExperiment",
                           "readinessAttempts","resources","hashes","remoteHashes")}
    for f in (parent,*sorted(HERE.glob("*.py")),HERE/"refinement.inc"):
        p["hashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    first=2431754011
    lines=list(dict.fromkeys(tuple(line) for i in range(6) for line in fresh_openings(first-200+i)))
    assert len(lines)>=51
    p["resources"]["maximumWorkers"]=56
    p.update(id=JOB,runner="benchmarks/v8_rc4_solver_updates/study.py",output="results/"+JOB,bootstrapSeed=first-10,
             probeSeed=first-15,panels=dict(smoke=dict(firstSeed=first,openings=[[],lines[50]],opponents=["v7"],arms=["refined"]),
                 direct=dict(firstSeed=first+1000,openings=lines[:50],opponents=["v7"],arms=["ordinary","refined"])),
             rationale="In RC4's archived 200 games versus submitted v7 plus 200 matched control games the median search completed 26041 versus 60971.5 updates. Median time after construction was 2.091 versus 1.100 seconds. The treatment tests whether finishing more solver passes on RC4's wider tree improves points.",
             intervention="Both colors use exact RC4 settings: fast updater, 256 refill, no extra 128, joint expansion, White-only sighting. After completion of original parallel work and ordinary settlement, on timed turns with multiple choices and fewer than 61000 completed updates, continue solving the same tree. Freeze expansion. Stop when reaching 61000 total or using the grant, whichever comes first. Grant = clamp((seconds left before hard worker deadline - 20)/10, 0, 4). Forecast next pass from previous duration. Charge all time to the real 180+2 bank. The reference action is sampled using a copy of the RNG for within-turn attribution.",
             evaluation="Check archive versus source and instrumented binary at fixed work with extension off and on. Four smoke games, both colors must exercise the extension and zero forfeits before field play. Then 200 games of each arm against frozen submitted v7 on the same 100 fresh opening seed blocks, both colors with identical per-seat seeds, half natural and half new four-ply prefixes. Randomized interleaved dispatch. Count all forfeits; hold on integrity/worker failure or repeated startup failure. No rerolls.",
             decision="Report points and color splits, completed and added passes, changed choices under coupled draw, fallback, clock cost and forfeits. Primary strength effect is refined minus ordinary RC4 against v7, stratified bootstrap over matched two-color opening blocks, 20000 draws. For nomination require actual increased mean updates, clean play and activation in both seats, at least 120/200 versus v7 with score lower bound above .50 and positive paired-effect lower bound. Independent replication needed before release. Never choose hyperparameters from interim games.")
    with (PLANS/(JOB+".json")).open("x") as stream:
        json.dump(p,stream,indent=2)
        stream.write("\n")

if __name__=="__main__":
    register()
