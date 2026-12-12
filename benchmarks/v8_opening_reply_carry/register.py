"""Seal the opening carry comparison before either scored arm starts."""
import json
from pathlib import Path
from benchmarks.v7_belief_tail.engine_study import digest
from benchmarks.v7_fresh_grid import register as starts

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
JOB="sketch5-v8-opening-reply-carry-2026-11-26-v1"
PARENT=starts.PLANS/"sketch5-v8-wide-white-sighting-400-2026-11-25-v2.json"


def register():
    source=json.loads(PARENT.read_bytes())
    p={k:source[k] for k in ("release","frozenExperiment","stockfish","modelPython","reserveBrain","resources",
        "previousStudy","hashes","remoteHashes","clock","opponents","readinessAttempts","startupFailureHold","operations","wideSources")}
    for path in (*HERE.glob("*.py"),HERE/"opening.inc",PARENT,ROOT/"benchmarks/v7_opening_clocks/branch_preparation.inc"):
        p["hashes"][str(path.relative_to(ROOT))]=digest(path)
    target=starts.PLANS/(JOB+".json")
    lines=[]
    seed=925830017
    while len(lines)<50:
        for line in starts.fresh_openings(seed):
            if line not in lines and len(lines)<50: lines.append(line)
        seed+=1
    p.update(id=JOB,output="results/"+JOB,runner=str((HERE/"study.py").relative_to(ROOT)),firstSeed=925610001,
        probeSeed=925720019,bootstrapSeed=925720021,openingSeed=925830017,openings=[o for line in lines for o in ([],line)],
        minimumArchiveMiB=1024,variants={mode:dict(target=256,extra=0,window=2) for mode in ("ordinary","prepared")},
        hypothesis="Spending opening time on additional compatible boards after unexpected views and on continuations after our chosen move yields more already-searched private replies and more terminal points against submitted v7.",
        design="400 full games at 180+2. 50 fresh natural-start seed blocks and 50 fresh quiet four-ply opening blocks. Both arms play each block in both seats against the same frozen v7 executable with matching per-seat seeds. Shuffle fixture order. CPU-only parallel isolated lanes. Prefix moves do not count as free opening decisions.",
        timing="Both arms get up to four seconds from search entry on unforced own turns 1 through 10 when bank >=40s and hard deadline >=4.25s away. Construction, leaf work, solver and preparation are paid inside this shared target. Belief update precedes it and is charged to the game clock. Normal settlement/finalization can overrun the soft target; log real referee charges and deadlines. Otherwise both use ordinary wide joint two-second settings. No early cutoff of a matching carried subtree on turn eleven.",
        method="The control fills toward 256 using ordinary path counts and spends the remaining window on joint solve/expansion. The candidate budgets at most a quarter of remaining time for fresh roots using smoothed prior fresh-root cost (initial 2ms). On supports <=512 it tries to fill distinct missing boards. On larger supports with zero already-expanded on-history continuation it widens up to 512 fresh boards; elsewhere it retains ordinary refill. 512 is the existing tactical sampler reservoir. It reserves the last 0.60s for the archived private-view preparation procedure under the committed move, up to 64 matching parent paths, round-robin among new view groups. Missing rare histories and larger beliefs can still be sampled incompletely. Neither policy uses referee truth or actual hidden replies in play.",
        measurement="Record matching paths and opponent move labels before this turn expands any root. A view hit reaches our actual private observation after our actual action; a response hit additionally has our own next moves expanded there. Post-game, join hidden opponent UCI to pre-existing matching-view candidates for secondary move-specific rates, which need not establish the whole true board. Count every return turn following a free opening decision through own turn 11; missing/fallback returns are misses, terminal games without a return are excluded. Preserve complete replay and both private traces. Report mean/referee opening time, node work, coverage refills, mechanism rate, points by seat and start, forfeits and paired uncertainty.",
        preflight="Verify source, model and Linux actor hashes; verify disabled fixed-work parity with submitted v7 in both seats, CPU isolation, three live private-observation decisions per mode and seat, nonempty prior-search matches, legal choices, equal four-second targets, novel preparation in the active player, and independently validate White's second-turn reported move labels against all possible replies from its known starting board.",
        analysis="Primary paired difference in game point share between arms; stratified 20000-resample opening/seed block bootstrap preserves both seats and all four games. Separate points against v7 from increment vs equal-clock wide control. Per-seed two-color difference in expanded-private-view coverage, with paired uncertainty; report true-move label coverage as secondary. Associations between per-game coverage and wins do not identify mediation.",
        gate="Earn at least 120/200 against v7, positive paired 95% lower bound vs control, increased prepared-view coverage, realized widening and preparation, complete telemetry, and zero forfeits on either arm before independent replication. No automatic release.",
        stopping="Finish all fixtures irrespective of interim score unless provenance, infrastructure, repeated startup failure or preflight fails. Preserve every started game and stderr; no rerolls.")
    with target.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")


if __name__=="__main__": register()
