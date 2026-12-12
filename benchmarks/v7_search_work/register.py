"""Seal matched opening blocks and experimental sources before any games."""
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_fresh_grid import register as previous

JOB = "sketch5-v7-refine-reply-grid-2026-11-23-v1"
TARGET = previous.PLANS/(JOB+".json")


def protocol():
    p = json.loads(previous.TARGET.read_bytes())
    del p["floors"]
    seed = 3973805001
    # Reuse the registered quiet-opening sampler; exclude only our own plan
    # from its archive scan, so the fresh-board grid is also excluded.
    blocks = []
    with patch.object(previous, "TARGET", TARGET):
        batch = 0
        while len(blocks) < 25:
            for line in previous.fresh_openings(seed+batch):
                if line not in blocks:
                    blocks.append(line)
            batch += 1
    p.update(id=JOB,output="results/"+JOB,runner="benchmarks/v7_search_work/study.py",
             openingSeed=seed,firstSeed=3973810001,probeSeed=3973857001,bootstrapSeed=3973857002,
             openings=blocks[:25],methods=["refine","reply"],extraMs=[250,500,1000,2000],
             question="Which use of additional search time improves the faster exact-belief engine against submitted v7?",
             design="Four extra-time levels per method. Each of eight settings plays 25 identical fresh four-ply openings in both colors, identical seat seeds, frozen tactical-32 opponent and 180+2. Shuffle the 400 full games across CPU lanes.",
             intervention="After ordinary construction, concurrent search and settlement, refine performs extra CFR passes on the fixed tree. Reply spends up to two thirds of the same allowance deepening the best two own moves, expanding the opponent menu and our answers to the top two responses across compatible roots in reach-weighted random order. Remaining time refines the enlarged tree. Both keep the original belief cap, roots, carry, evaluator and commit rule. Allowance = min(setting, max(0,(seconds until the original hard deadline minus 20)/20)); skip below 25 ms, fixed-work prefixes and single-action decisions. Time is charged to the bank. Atomic operations can overrun the soft target; record actual seconds.",
             interpretation="Report all eight scores, W/D/L, both colors, opening-block bootstrap 95% intervals and paired reply minus refine at each allowance. Report extra compute, changed decisions, fallback, clocks and every forfeit. A 30/50 arm with verified work and zero forfeits can be nominated only after all 400. Rank by points then lower budget then name. Grid intervals are exploratory. Independently confirm the single nominee before promotion. Earlier fast-only games provide historical context; no concurrent fast-only control in this request.")
    for path in [HERE/n for n in ("extra.inc","study.py","register.py","mechanics.py","fixture.json")]:
        p["hashes"][str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return p


if __name__ == "__main__":
    p = protocol()
    if TARGET.exists():
        assert json.loads(TARGET.read_bytes()) == p
    else:
        with TARGET.open("x") as f:
            json.dump(p, f, indent=2)
            f.write("\n")
