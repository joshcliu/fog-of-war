"""Register paired Black exchange interventions on fresh v7 games."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v8-exchange-plan-2026-11-25-v1"


def register():
    folder = ROOT/"benchmarks/plans"
    source = json.loads((folder/"sketch5-v8-black-board-rules-2026-11-25-v1.json").read_bytes())
    p = {k:source[k] for k in ("baseLaboratory","clock","example","frozenExperiment","modelPython",
                                "opponent","release","remoteHashes","resources","stockfish")}
    openings = []
    for seed in (519002017,519002027,519002041):
        for line in fresh_openings(seed):
            if line not in openings:
                openings.append(line)
    assert len(openings)>=24
    p.update(id=JOB, output="results/"+JOB, runner="benchmarks/v8_exchange_plan/study.py",
             hashes={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest()
                     for f in sorted(HERE.iterdir()) if f.suffix in (".py",".hpp")},
             origins=[dict(seed=519010093+4096*i, opening=openings[i//2] if i%2 else []) for i in range(48)],
             qualificationSeed=519000061, bootstrapSeed=519000073, seconds=1.0,
             enrollment="First ordinary Black search between pre-move plies 5 and 79 that captures a visible minor or major piece with one of its own minor or major pieces, with >=12s left and both supervisors quiescent. Includes recaptures and initiated captures. No conditioning on outcome, referee board, White move, or plan availability. Nonenrolled games count separately.",
             preparation="Read only v7 actual positive-mass Black histories after its normal decision. Use all if <=32, otherwise systematically resample 32 according to native reach times chance. Forecast White from the common simulated White private history policy (90%) and uniform legal (10%); uniform legal if missing. Enumerate legal White replies. Build tables keyed by both Black observations after the fixed capture and after the White reply; exclude simulated terminal endpoints. In descending mass order, alternating the first recapture and nonrecapture group when both exist, evaluate every legal Black follow-up at depth one using the v7 leaf evaluator with exact fog terminals. Pool according to conditional mass, up to 8 weighted endpoint samples per observation. One second wall budget; complete groups survive a deadline. Use a plan only on exact history/own-move match with identical fresh private menu, with >=0.02 advantage over ordinary v7's next decision in Black value units. Original choice otherwise. Optional lab command; all ordinary actions v7.",
             design="48 fresh starts, half natural and half unseen four-ply starts, only submitted v7 as White. Three branches per enrolled origin: ordinary no-cost v7, v7 charged measured plan creation, and paid v7 allowed one planned second action. All play the same first exchange and start with matched seeds, trees, clocks. The paid pair share the actual White response, second ordinary Black search, and exact result when the plan abstains or agrees. At a switch fork both seats after the normal search and synchronize future streams. Resolved in random arm order. Full 180+2 games to terminal. No further interventions. Keep all failures.",
             whiteAnalysis="Report actual White moves, visibility, whether a recapture was available, played or declined, other captures and king attacks. Record White's submitted policy and Black's precomputed forecast. Only the latter goes into the candidate. All referee classifications done post decision. White's private motives remain unobserved.",
             gates="Pass frozen-parent default parity, identical-action fork, lookup misses and private table checks before games. Report paired terminal Black gain with 95% bootstrap by origin, both paid-plan minus paid-control and paid-plan minus ordinary. To advance require >=16 enrolled, >=8 changed, positive lower bounds in both comparisons and zero forfeits on any path. No additional cases, rerolls or tuning. Conditional branch analysis is diagnostic.")
    with (folder/(JOB+".json")).open("x") as f:
        json.dump(p,f,indent=2); f.write("\n")


if __name__ == "__main__":
    register()
