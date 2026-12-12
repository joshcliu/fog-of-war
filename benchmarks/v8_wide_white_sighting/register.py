"""Register 200 fresh paired White starts before examining the new candidate."""
import json
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_belief_tail.engine_study import digest
from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_color_width.register import STUDY as AFTER

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v8-wide-white-sighting-400-2026-11-25-v1"
TARGET = starts.PLANS / (JOB + ".json")


def register():
    if TARGET.exists():
        raise FileExistsError(TARGET)
    original = starts.PLANS / (AFTER + ".json")
    p = json.loads(original.read_bytes())
    src = Path("results/sketch5-v8-root-width-time-800-2026-11-25-v1/sources")
    for path in (ROOT/src).iterdir():
        if path.is_file():
            p["remoteHashes"][str(path.relative_to(ROOT))] = digest(path)
    for path in (original, HERE/"build.py", HERE/"register.py", HERE/"study.py", HERE/"route.sh",
                 ROOT/"benchmarks/v7_sighting_games/score.hpp", ROOT/"benchmarks/v7_sighting_games/search.inc"):
        p["hashes"][str(path.relative_to(ROOT))] = digest(path)
    lines = []
    seed = 897830013
    with patch.object(starts, "TARGET", TARGET):
        batch = 0
        while len(lines)<100:
            for line in starts.fresh_openings(seed+batch):
                if line not in lines and len(lines)<100:
                    lines.append(line)
            batch += 1
    p.update(id=JOB, after=AFTER, output="results/"+JOB, runner="benchmarks/v8_wide_white_sighting/study.py",
        openingSeed=seed, firstSeed=897610001, probeSeed=897720019, bootstrapSeed=897720021,
        openings=[opening for line in lines for opening in ([],line)], wideSources=str(src),
        rationale="The former 32-root sighting policy helped White most on prescribed starts. Test its incremental value at the newer 256-root width and two-second clock.",
        design="200 paired White starts, 100 natural with distinct seeds and 100 fresh quiet four-ply prefixes. Each policy plays submitted v7 Black from the identical opening, per-seat seeds and 180+2 clock. 400 shuffled games. The new player's Black route is byte-identical to the existing wide parent; validate it in preflight.",
        intervention="Keep the parent faster belief, carry, 256 target, ordinary White refill and joint two-second cap. For White only enable the original private-history opponent-sighting probe once on worker zero at 20 to 70 percent of the ordinary first window. No added time, reveal filter, preparation, special refinement, or change to the opponent. Compare against the archived wide player under identical clock rules. Black routes to the parent with its existing extra 128-board refill.",
        preflight="Verify pinned files, archive and CPU isolation. Compare original direct and routed fixed-work outputs and compare both new seat routes to those outputs. A timed White native turn must grant extra time and perform a sighting call. Audit activation, actual directed expansions, extra-window work, time and forfeits in the full matches.",
        analysis="Report terminal points and the within-start change separately for natural and prescribed starts and equally weighted overall. Stratified paired bootstrap with 20000 draws, resampling matched starts within each half. Report directed turns, seconds, expansions, fallback, clock and operational forfeits. White-only results do not establish overall strength.",
        gate="Nominate for a fresh color-balanced test if at least 120/200 White points, the paired effect lower bound is positive, natural-start effect is positive, both policies actually expand during the extra second, sighting directs expansions and there are zero forfeits. No submission from this test.",
        stopping="Finish the roster regardless of interim scores. Hold after isolation, provenance or repeated startup failure; preserve original receipts and every played game.")
    with TARGET.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")


if __name__ == "__main__":
    register()
