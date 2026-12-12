"""Freeze the three schedules and fresh two-color opening blocks before play."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_wide_deep_forks.register import JOB as PREVIOUS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT / "benchmarks/plans"
JOB = "sketch5-v8-interleaved-opening-forks-2026-11-27-v1"


def register():
    target = PLANS / (JOB + ".json")
    if target.exists():
        raise FileExistsError(target)
    parent = PLANS / (PREVIOUS + ".json")
    old = json.loads(parent.read_bytes())
    plan = {k:old[k] for k in ("clock","frozenExperiment","opponent","stockfish","modelPython","release",
                                "example","baseLaboratory","censusSources","hashes","remoteHashes","resources")}
    for path in [parent, *sorted(HERE.glob("*.py")), HERE/"alternating.hpp"]:
        plan["hashes"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    openings = fresh_openings(1872436789)
    plan.update(id=JOB, output="results/"+JOB, runner="benchmarks/v8_interleaved_opening/study.py",
                queuedAfter=PREVIOUS, seconds=1., qualificationSeed=1872419031, bootstrapSeed=1872419069,
                origins=[dict(block=i, side=side, turn=4+(i//2)%4, seed=1872301009+4096*i,
                              opening=openings[i//2] if i%2 else []) for i in range(16) for side in (0,1)],
                rationale="Earlier wide+deep improved actual reply follow-up coverage from 22/31 to 28/31 while median completed solves fell from 655 to 156 and points from 15.5 to 13. Test alternating expansion and strategy integration with an observable stopping rule.",
                design="32 fresh decisions in 16 two-color blocks; eight natural starts, eight independent unused quiet four-ply starts. Own moves 4-7 balanced within each opening stratum. Inherit the previous eligible opening census, private histories, trees, both clocks and both supervisor backups. Minimum 12s, no selection by move or outcome. A single one-second intervention per branch. Each finished branch faces parity-checked frozen submitted v7.",
                schedules="wide and deep use the unmodified preceding probe. alternating uses the same initial reach/chance root distribution, own-action mixture, exploratory opponent weighting and commitment rule. Alternate 60ms soft expansion and 60ms soft solving. In the first expansion, prioritize breadth for 20ms or until 128 misses, then also open own follow-ups. Stop new expansion after two consecutive incorporated batches in which the top action is unchanged and total variation of the root policy is below 0.05; stop on exhausted sampled frontier, memory or reserve. Preserve all completed work, and devote the rest of the second to solving. Reserve at least 300ms, increasing to twice the longest observed completed pass. Only a completed solver update can publish a new choice. The within-batch change is a scheduling signal; ordinary solver dynamics can contribute.",
                fairness="One common debit equal to max(1s, all actual probe times), independently randomized order of probes and terminal playouts, identical pre-fork native signatures and shared future RNG streams. Retain continuations on move agreement. Source and compute lock, at most 32 disjoint 4-thread fork families, 24 GiB total RSS watchdog per family, 64 GiB host reserve and original per-process limits. No hidden information enters any player.",
                qualification="On Linux compare all three fixed-work replay prefixes with submitted v7, verify the identical-action snapshot control, issue all three real probes, require matching positive root counts, a complete solve in each, no follow-up menus in wide, positive in deep, and at least two integrated batches and a real integrated follow-up in alternating. Stop on infrastructure failure; no replacement of failed origins.",
                primary="Alternating minus wide terminal points per scheduled origin; zero paired change for a missing fork. Stratified two-color opening-block percentile bootstrap 95%, 10000 resamples. Secondary paired comparison against fixed deep. Report points and denominators, both colors, changed moves, transitions, paired actual-reply coverage on first return, completed updates and forfeits.",
                advancement="Advance to a separate whole-game study only if >=24 enrolled, >=75% integrate at least one deeper follow-up, >=24 matched returns against deep with >=90% alternating actual reply coverage and at most one fewer hit than deep, higher median completed updates than fixed deep, positive paired 95% lower bound vs wide, at least as many points as deep, and zero forfeits or integrity failures. No promotion from forks.")
    with target.open("x") as f:
        json.dump(plan,f,indent=2)
        f.write("\n")


if __name__ == "__main__":
    register()
