"""Freeze the composition, matchup list and fresh paired seeds before any match."""
from datetime import datetime,timezone
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_small_pool.package import SOLVER,SOLVER_HASH,SMALL,SMALL_HASH,OUT,package
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

if __name__=="__main__":
    cohort="sketch5-compiled-small-pool-2026-11-14-rc1"
    prior="benchmarks/plans/sketch5-complete-small-pool-2026-11-14-rc1.json"
    p=read(ROOT/prior)
    with compute_slot("assemble and hash compiled small-pool checkpoint"):
        digest=package()
    p.update(id=cohort,registeredAt=datetime.now(timezone.utc).isoformat(),runner="benchmarks/compiled_small_pool/games.py",
             output="results/"+cohort,archive=str(OUT.relative_to(ROOT)),archiveSha256=digest,preflightSeed=118070001,
             hypothesis="Faster solver passes may offset the cost of complete coverage on 33 to 64 represented boards. "
             "Compose frozen RC2 traversal with the previously tested small-pool policy without retuning. "
             "Parent screen scores motivate the experiment but cannot predict or count toward the new scores.",
             selectionRule="Pass Linux package parity, width contract and both-color short-clock safety. Finish 24 fresh "
             "180+2 games against each of Auxiliary Recovery and opening-only Misty, paired by seed and color. Require "
             "at least 15 points per opponent, zero forfeits, clean clocks and at least one completed widened search in "
             "normal-clock games. Independent frozen-release and replication trials required before submission.",
             exclusionRule="Only transplant the verified small-pool policy and its launch hook onto the corrected compiled solver. All arena clocks, evaluator, guard and fallback remain the parent specifications.")
    p["resources"]["maximumWorkers"]=48
    for i,g in enumerate(p["games"]):
        old=g["seed"]
        new=118080001+(100 if g["opponent"]=="misty-opening" else 0)+(1000 if g["stage"]=="population" else 0)+(old-1)%100
        g["id"]=g["id"].replace(str(old),str(new))
        g["seed"]=new
    assert len(p["games"])==52 and len({g["id"] for g in p["games"]})==52
    for f in [prior,"benchmarks/compiled_small_pool/register.py","benchmarks/compiled_small_pool/package.py",
              "benchmarks/compiled_small_pool/games.py","scripts/remote_compiled_small_pool.py","scripts/learning/compiled_small_pool_worker.py"]:
        p["hashes"][f]=sha(ROOT/f)
    p["remoteHashes"].update({SOLVER: SOLVER_HASH,SMALL: SMALL_HASH})
    dest=ROOT/"benchmarks/plans"/(cohort+".json")
    save(dest,p)
    print(cohort,digest,len(p["games"]))
