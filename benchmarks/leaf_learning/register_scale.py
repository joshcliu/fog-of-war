"""Pin the previously selected private panel and new, balanced game seeds."""
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha


def register():
    study="sketch5-leaf-scale-2026-11-18-rc1"
    paths=ROOT/"benchmarks/plans"
    old=read(paths/"sketch5-continuation-crossover-2026-11-18-v1.json")
    panel=read(paths/"sketch5-solver-cost-profile-2026-11-18-v2.json")
    games=read(paths/"sketch5-fast-material-games-2026-11-18-v1.json")
    positions=panel["cases"]
    assert len(positions)==len(set(positions))==24
    files={k for k in old["hashes"] if k.startswith(("benchmarks/","scripts/","vendor/","research/"))}
    files.update(k for k in games["hashes"] if k.startswith(("benchmarks/","scripts/","vendor/","research/")))
    files.update(positions)
    files.update(("benchmarks/opponent_slip/native.py","benchmarks/full_belief/twin_remainder.py",
                  "benchmarks/plan_returns/opening_games.py","benchmarks/search_value_checkpoint/package.py"))
    for f in ("scale_package.py","register_scale.py","scale_study.py","scale_contract.py"):
        files.add("benchmarks/leaf_learning/"+f)
    remote={k:v for k,v in old["remoteHashes"].items() if k.startswith(old["payload"]+"/") or "installation-manifest" in k}
    archive=games["archives"]["release"]
    remote[archive]=games["remoteHashes"][archive]
    hypotheses=dict(change="Scale ordinary material and Stockfish centipawn values by tanh(cp/1000), parent tanh(cp/500). Same terminal overrides, clocks, 32 roots, solve/guard rules. The normalized 0.2 guard band is held fixed so its effective cp meaning can change.",
       selection=panel["selection"],reuse="Panel previously used to profile a different RC4 player. All 24 included. This is a mechanism panel, not independent strength evidence.",
       measurement="Independent processes and caches per arm. Cross archived clocks, same new seed, same private transcript. Compare on/off at 16 passes, and unmodified release twice against candidate at normal deadlines. Keep every fallback and completed decision checkpoint.",
       gate="All 24 cases and 144 clean actor receipts, private identity and legal moves, both evaluator scales and king overrides verified, identical fixed roots. At least 20 fully matched 16-pass cases with zero control parity discrepancies, at least one changed final move and changed native value, median fixed-work turn time ratio at most 1.25. Log identical-player timed variation independently.",
       strength="If diagnostics pass, 8 short-clock safety games, then 24 fresh 180+2 games versus frozen v5. Complete balanced screen, >=15/24, zero forfeits, clean resource and private-move audits. Passing requires further independent games and other opponents before submission. No reroll.")
    matches=[]
    for stage,base,n in (("safety",1938473000,4),("screen",1938474000,12)):
        batch=[dict(id=f"{stage}-{base+i}-{color}",stage=stage,pair=i,seed=base+i,white=color=="white")
               for i in range(n) for color in ("white","black")]
        random.Random(base).shuffle(batch)
        matches.extend(batch)
    result=dict(id=study,output="results/"+study,runner="benchmarks/leaf_learning/scale_study.py",
        python=old["python"],nativePython=old["nativePython"],payload=old["payload"],rosterPlan=old["rosterPlan"],
        archive=archive,cases=positions,decisionSeed=1938472000,design=hypotheses,games=matches,
        resources=dict(maximumWorkers=24),maxGameSeconds=games["maxGameSeconds"],
        clocks=dict(safety=games["clocks"]["safety"],screen=games["clocks"]["population"]),
        hashes={f:sha(ROOT/f) for f in sorted(files)},remoteHashes=remote)
    save(paths/(study+".json"),result)
    print(len(files),"pinned inputs and",len(matches),"conditional games")


if __name__=="__main__":
    register()
