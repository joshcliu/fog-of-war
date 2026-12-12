"""Seal a small, terminal-outcome screen before any fork is played."""
from pathlib import Path
import hashlib
import json

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PLANS=ROOT/"benchmarks/plans"
JOB="sketch5-v8-wide-deep-opening-forks-2026-11-26-v1"
AFTER="sketch5-v8-carry-cutoffs-2800-2026-11-26-v2"


def register():
    target=PLANS/(JOB+".json")
    if target.exists():raise FileExistsError(target)
    parent=PLANS/"sketch5-v8-before-commit-forks-2026-11-26-v2.json"
    old=json.loads(parent.read_bytes())
    plan={k:old[k] for k in ("clock","frozenExperiment","opponent","stockfish","modelPython","release",
                              "example","baseLaboratory","censusSources","hashes","remoteHashes")}
    for f in [parent,*sorted(HERE.glob("*.py")),HERE/"probe.hpp"]:
        plan["hashes"][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    first=1107260017
    openings=fresh_openings(1107269053)
    origins=[dict(block=i,side=side,turn=4+(i//2)%4,seed=first+4096*i,
                  opening=openings[i//2] if i%2 else []) for i in range(16) for side in (0,1)]
    plan.update(id=JOB,output="results/"+JOB,runner="benchmarks/v8_wide_deep_forks/study.py",queuedAfter=AFTER,
        origins=origins,seconds=1.,qualificationSeed=1107269033,bootstrapSeed=1107269011,
        resources=dict(maximumWorkers=32,reserveGiB=64,rssGateGiB=24,placementSampleSeconds=1),
        hypothesis="Following likely opponent replies into our own next move on a broad opening tree earns more game points per second than opening additional reply menus alone.",
        design="32 fresh live decisions, both seats on 16 seed blocks. Eight natural starts and eight fresh four-ply starts. Own turns 4 to 7 balanced within each opening stratum. A common eight-turn census actor plays versus a forkable parity-checked submitted v7. At the specified turn both policies inherit the already completed normal decision, including its ordinary preparation. Both preserve the private histories, roots, subtrees, caches and opponent state. Fork every eligible decision with >=12 s remaining, independently of move, lead, uncertainty or outcome.",
        intervention="An extra second on each private tree. Up to 0.75 s for expansion, then full-tree regret updates through the end of the second. Sample eligible roots proportional to native reach x chance. Choose our moves from the common root strategy with 20% uniform exploration. Wide spends expansion on new opponent reply menus. Wide+deep does the same through 0.375 s, then also follows a modeled opponent reply and expands our next full legal menu. Among expandable replies, weights use 90% modeled policy / 10% uniform, times 1 to 2 according to how unsettled our follow-up strategy is (unseen gets 2). 256 consecutive unproductive draws end a phase early. Never discard carried nodes, condition on referee information, or select a different opponent in a branch.",
        decision="Last completed full solver update supplies the move, native provisional move if no update. Shared draw for the purified private root strategy. Keep each branch's new subtrees even on move agreement. Common debit is the greater of one second and both measured probe costs. Search continues with the ordinary wide policy thereafter. Clocks, future random streams and pre-fork signatures must agree. Randomize probe and playout order separately.",
        integrity="Linux fixed-work release parity, identical-move snapshot control, both real interventions exercised before games, zero deeper menus in wide and positive in deep. 8 GiB per-process address space as usual; 24 GiB watchdog per entire multi-process fork family, 64 GiB host reserve, 32 exclusive four-thread lanes if available. All owned workers stay under the process-tree watchdog. Save the prefix, intervention receipts, terminal replays, all failures, and missing forks. New admissions stop on infrastructure error.",
        decisionRule="Report score changes, loss-to-win and win-to-loss transitions, changed moves, actual extra depths and completed solver updates. The paired effect per scheduled decision includes zero for unavailable origins, grouped by two-color opening block and stratified by opening type (10,000 bootstrap draws, 95% interval). Only suggest a larger match if >=24 eligible forks, >=75% of them actually deepen and complete a solver update, a positive lower bound, and zero forfeits. No rerolls, promotion or opening selection from this pilot.")
    with target.open("x") as f:
        json.dump(plan,f,indent=2);f.write("\n")


if __name__=="__main__":register()
