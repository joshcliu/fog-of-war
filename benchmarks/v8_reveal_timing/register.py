"""Seal the private-observation timing comparison before running either schedule."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_matched_solver_order.register import JOB as PREVIOUS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT / "benchmarks/plans"
JOB = "sketch5-v8-reply-reveal-timing-2026-11-27-v1"


def register():
    parent = PLANS / (PREVIOUS + ".json")
    old = json.loads(parent.read_bytes())
    plan = {k: old[k] for k in ("clock", "frozenExperiment", "opponent", "stockfish", "modelPython",
                                "release", "example", "baseLaboratory", "censusSources", "hashes",
                                "remoteHashes", "resources")}
    for path in [parent, *sorted(HERE.glob("*.py")), HERE / "reveal.hpp"]:
        plan["hashes"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    openings = fresh_openings(2082174703)
    plan.update(
        id=JOB, runner="benchmarks/v8_reveal_timing/study.py", output="results/" + JOB, queuedAfter=PREVIOUS,
        qualificationSeed=2082168103, bootstrapSeed=2082172243,
        origins=[dict(block=i, side=side, turn=4+(i//2)%4, seed=2082010113+4096*i,
                      opening=openings[i//2] if i%2 else []) for i in range(16) for side in (0, 1)],
        hypothesis="A fixed grant can reach more useful continuations if assigned after the player sees the opponent reply. This should improve eventual points if the extra concentration matters.",
        allocation="Duplicate the private opening actor and lock its native move. The early branch runs before the opponent is asked to act. Generate the opponent reply once with an unmodified v7 private seat. The late branch gets exactly the two ordinary 64-square private views (after own move and after reply). Never pass the reply move or referee board to the probe. Retain the pre-reply tree in both copies to isolate the effect of knowing the observations on where to expand. Both branches subsequently perform the ordinary belief update, carry and search on identical wire views. This does not test rebuilding a separate post-reply solver.",
        work="128 completed legal move-list expansions and 64 full strategy updates each. Start under the locked move, weight roots by reach and chance, sample predicted actions with 90% native policy and 10% uniform exploration. After observations, keep only paths matching both private views. Walk to an unexpanded move list within eight steps from the next decision, with up to 8192 draws. Opening an opponent reply menu is charged as one shared prerequisite. No elapsed-time cutoff for the grant. Node identities, evaluator calls, children and traversal visits can differ. Log these and wall time. Report how many added menus descend from the actual private observation in each branch.",
        clocks="Both probes are off-clock. Both continuations resume from the identical 180+2 banks after the single shared opponent reply. All ordinary decisions are charged in full. Opening actor is the prior wide census-and-carry laboratory policy. Opponent is the parity-qualified forkable submitted v7.",
        safety="Require default-off three-binary fixed replay parity, existing duplicate-action fork control, identical blind grant receipts on twins, matching initial actor and opponent copies, identical future random streams and private views. No post-reveal selection outside its private information set. Recheck terminal replay frames. Preserve every forfeit. Infrastructure error stops admissions. Up to 32 disjoint four-thread families and 24 GiB per-family safety ceiling.",
        primary="After minus before terminal points per 32 scheduled origins, zero difference for missing pairs before terminal play. Stratified 10000-draw bootstrap of 16 two-color opening blocks. Report eligible-only points, transition counts and colors, actual view coverage and changed return moves. Separate fresh charged-clock replication only if >=24 eligible, zero forfeits and paired 95% lower bound >0. Exclude an origin before terminal continuations if no qualifying opening search, insufficient menus on either side, shared terminal reply or unavailable clean shared opponent snapshot. Preserve counts and reasons. No rerolls, arena upload or automatic promotion.")
    with (PLANS / (JOB + ".json")).open("x") as out:
        json.dump(plan, out, indent=2)
        out.write("\n")


if __name__ == "__main__":
    register()

