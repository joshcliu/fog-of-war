"""Register a mechanism-only comparison with a common scored frontier."""
import hashlib
import json
from pathlib import Path
from benchmarks.v7_fresh_grid.register import fresh_openings
from benchmarks.v8_interleaved_opening.register import JOB as PREVIOUS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLANS = ROOT/"benchmarks/plans"
JOB = "sketch5-v8-matched-solver-order-2026-11-27-v1"


def register():
    target=PLANS/(JOB+".json")
    if target.exists():raise FileExistsError(target)
    parent=PLANS/(PREVIOUS+".json")
    old=json.loads(parent.read_bytes())
    p={k:old[k] for k in ("clock","frozenExperiment","opponent","stockfish","modelPython","release","example",
                           "baseLaboratory","censusSources","hashes","remoteHashes","resources")}
    for path in [parent,*sorted(HERE.glob("*.py")),HERE/"order.hpp"]:
        p["hashes"][str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    openings=fresh_openings(1702174703)
    p.update(id=JOB, runner="benchmarks/v8_matched_solver_order/study.py",output="results/"+JOB,queuedAfter=PREVIOUS,
             qualificationSeed=1702168103,bootstrapSeed=1702172243,
             origins=[dict(block=i,side=side,turn=4+(i//2)%4,seed=1702010113+4096*i,
                           opening=openings[i//2] if i%2 else []) for i in range(16) for side in (0,1)],
             design="One change only: when a fixed frontier is revealed during a fixed number of solver updates. 32 fresh two-color opening decisions; 8 natural and 8 new four-ply opening blocks. Sample uniformly across own moves 4-7 within each stratum. Both branches share the focal actor, submitted v7 opponent, full private histories, tree, posterior, model, current clock, future RNG streams and choice rule.",
             fixedWork="Neutral actor evaluates up to 128 new menus once before fork (up to 8192 attempts, no solver updates); roots from current reach x chance, own policy mixed with 20% uniform, opponent reply preference uses 90% policy plus 10% exploration times one plus follow-up uncertainty. Hide the extension before cloning. Require >=8 menus, including at least one actual deeper follow-up. Both copies reveal every identical menu in the same order, with bit-identical leaf values and children; no new evaluator calls allowed. Batch reveals all at once then solves 64 times. Alternating reveals eight successive fractions and completes eight solver iterations after each. No early stopping or wall-time cutoff on planning or either solve. Visits may differ because each pass traverses a different active tree. Record actual CFR/value visits, wall time and policy in both arms.",
             clocks="Mechanism study: neither branch is charged planner/probe wall time. Resume terminal play from the same original remaining banks, crediting the same increment for the fork move. The normal 180+2 game clock applies to ordinary play before and after. A host/resource abort is an infrastructure error and supplies no completed-work score.",
             safety="Before origins, require Linux frozen v7 private replay parity, the old identical-action control, and two batch clones returning exactly identical root policies, move, counts and traversal work. Require identical layout fingerprints, child counts, 64 full solves and zero extra Stockfish calls for every arm. Replays and original clock parity must agree. Freeze both outcomes on agreement too. Max 32 disjoint four-thread families, 24 GiB aggregate watchdog and existing memory safeguards. Stop new admissions on failed integrity; no rerolls.",
             primary="Paired difference in terminal points (alternating minus batch) per scheduled origin. Score no-fork pairs as zero delta. 10000 stratified opening-block bootstrap draws; two-color blocks, natural/prefix strata. Secondary: moves changed, wins saved/cost, actual reply followups, visits and elapsed times. Recommend separate replication only if at least 24 eligible, no forfeits/integrity failures and primary 95% lower limit positive. No arena-strength claim from uncharged intervention time.")
    with target.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")


if __name__=="__main__":register()
