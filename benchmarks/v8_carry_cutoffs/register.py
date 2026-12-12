"""Freeze all policies and both sets of opening blocks before game one."""
import json
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_carry_cutoffs import analysis, build
from benchmarks.v8_opening_taper.register import JOB as PARENT

JOB="sketch5-v8-carry-cutoffs-2800-2026-11-26-v1"


def register():
    source=starts.PLANS/(PARENT+".json")
    target=starts.PLANS/(JOB+".json")
    p=json.loads(source.read_bytes())
    for f in (source,*sorted(f for f in build.HERE.iterdir() if f.suffix in (".py",".inc"))):
        p["hashes"][str(f.relative_to(build.ROOT))]=build.taper.census.wide.grid.engine.digest(f)
    lines=[]
    initial=991140281
    with patch.object(starts,"TARGET",target):
        seed=initial
        while len(lines)<100:
            for line in starts.fresh_openings(seed):
                if line not in lines and len(lines)<100:lines.append(line)
            seed+=1
    panels={"match":dict(firstSeed=991810073,openings=[o for line in lines[:50] for o in ([],line)]),
            "confirmation":dict(firstSeed=993810073,openings=[o for line in lines[50:] for o in ([],line)])}
    p.update(id=JOB,output="results/"+JOB,runner="benchmarks/v8_carry_cutoffs/study.py",queuedAfter=PARENT,
        openingSeed=initial,firstSeed=panels["match"]["firstSeed"],openings=panels["match"]["openings"],
        probeSeed=991720089,bootstrapSeed=991720093,panels=panels,cells=analysis.cell_map(),anchor=analysis.ANCHOR,
        hypothesis="Once an actual reply enters a deep carried branch, yesterday's breadth has future value. This return may saturate at a smaller root target, and the clock price of reaching a target varies by belief size. Both cutoff main effects, the extremes interaction, and the cost of discarding eligible subtrees are identifiable from terminal points on matched starts.",
        design="3 x 4 carry-on factorial: 4s, 16s, or no extra per-turn time ceiling; 256, 4096, 16384 or no extra distinct root ceiling. The earlier eighth-turn median was 1926 boards, p90 43805. Add discard-after-harvest controls at (16s,4096) and (bank only,uncapped). 14 arms x 200 full games against the unchanged submitted v7. All 100 fresh two-color opening blocks shared across arms at 180+2, 50 natural/50 unused four-ply lines, balanced seat seeds within strata. Shuffle all arms together up to 40 disjoint lanes. Hold solver/refinement, preparation, model, belief, sampled order method and hard protections fixed. No move-eight cutoff. Frozen v7 is the only opposing bot.",
        baseline="Anchor is the unchanged bank taper with carry, no extra time ceiling and no extra width ceiling. All arms use one hash-locked native binary with logged settings; default-off release parity is tested. The 256 treatment is a restriction on this challenger.",
        method="Compute the existing root wallet 0.5*B*min(1,B/180) with spendable bank after belief update and supervisor reserve. Time treatment clamps the wallet from search start at 4s/16s or lets the wallet stand. The cutoff is soft for root construction, checked at completed root boundaries. In census mode, the width setting prevents fresh insertions after reaching the target number of distinct compatible boards including represented carry. Never drop carry at a width bound even if already above it. Existing tactical refill toward 256 applies when the wallet cannot cover the ordinary width. All variants keep belief and private history. Dedicated discard controls measure eligible subtrees in the identical harvest, then drop those paths before refill on free decisions; prior scalar values, price estimate, prefix processing and belief state persist. They pay the harvest cost, so the contrast estimates the value of retaining its output.",
        timing="Largest wallet is about 90 seconds at 180 spendable, 22.5 at 90, 2.5 at 30, before safety and memory effects. Stop time and width can coincide. No extra per-turn time limit on belief updates. No fixed node cutoff or change to free-turn refinement relative to the parent taper. Only accepted play is game-scored.",
        preflight="Pin all source and frozen v7 assets, test parent default-off behavior and native private fixtures on both seats. Check width-stop identities for 256/4096, broad 16384, the 4s grant, the low-bank tactical path, eligible paths retained vs discarded at identical host inputs. Every actual game verifies flags, root counts, carry, wallet and trace alignment.",
        measurement="Report every score W/D/L, color, start stratum, forfeits, fallback, referee seconds, games below 5/10/30 seconds, width/time/memory stops, clock and width simultaneously binding, retained paths and newly searched boards, and actual replies already searched deeply on next return. Separate pre-discard forecasts from retained deep replies, and turns 1-8, 9-16, 17+. Full scores primary; mechanism and low-bank conditional figures descriptive. Main effects average adjacent time levels over all four widths and adjacent widths over all three time levels, plus the extremes difference-in-differences and two matched carry/discard comparisons. Use the same 20000 stratified bootstrap draws of entire two-color seed blocks for all 95% intervals.",
        gate="After the complete clean screen only a carry-on nonanchor can be selected. Require >=120/200, paired 95% lower score above 50%, positive one-sided Bonferroni-adjusted 95% lower advantage over anchor (11 eligible comparisons), observed binding of each specified cutoff and actual carry, zero forfeits across panel. Take highest points; tie break by predeclared lexicographic mode ID. Automatically lock the exact same binary/flags and compare nominee and anchor in 200 games each on 100 reserved, fresh two-color blocks. Require the same score and clock criteria and a positive two-sided 95% lower advantage. No release before independent replication; no pooling stages.",
        stopping="Complete all fixtures without outcome-based early stopping. Existing isolation, startup, provenance and worker failure gates stop admissions. Preserve all failures and partial ledgers; no racing existing jobs, repeated seeds or automatic promotion.")
    if target.exists():
        assert json.loads(target.read_bytes())==p
    else:
        with target.open("x") as f:json.dump(p,f,indent=2);f.write("\n")

if __name__=="__main__":
    register()
