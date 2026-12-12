"""Pin matched interventions in positions collected by the guided player itself."""
from datetime import datetime, timezone
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def register():
    source = "sketch5-apprentice-world-search-2026-11-16-v1"
    design = "benchmarks/plans/hybrid-intervention-origins-2026-11-16-v1.json"
    discovery = "results/local-hybrid-intervention-origins-2026-11-16-v1"
    name = "sketch5-hybrid-interventions-2026-11-16-v1"
    destination = ROOT/"benchmarks/plans"/(name+".json")
    assert not destination.exists()
    prior = read(ROOT/"results"/source/"protocol.json")
    result = read(ROOT/"results"/source/"review.json")
    assert result["completed"] == 144 and result["forfeits"]==0
    origins = read(ROOT/discovery/"review.json")
    cases = read(ROOT/discovery/"cases.json")
    assert origins["sourceProtocol"]==sha(ROOT/"results"/source/"protocol.json")
    assert origins["casesSha256"]==sha(ROOT/discovery/"cases.json")
    assert len(cases)+len(origins["unavailable"])==48 and not origins["technicalPilot"]
    p = {key:prior[key] for key in ("python","nativePython","payload","rosterPlan","resources","weights")}
    p.update(id=name, registeredAt=datetime.now(timezone.utc).isoformat(), discovery=discovery, cases=cases,
             output="results/"+name, design=design, runner="benchmarks/plan_returns/hybrid_intervention_study.py",
             bootstrapSeed=206119901, branchWallSeconds=1200, maxSuffixPlies=1536, repeats=2, gpus=[],
             estimand="Difference in terminal game points from forcing the hybrid or native move at the same disagreement, when the frozen hybrid makes every later decision for its seat. Play against the original defending policy, with common restored private histories, native enumeration, clocks and fresh random seed in each pair. Fresh process reconstruction does not recreate all internal caches or the original timing path.",
             safety="First both actions from one different-color origin against each defender. Referee and private wire, exact private-history hash at every live guided decision, unchanged legal menus, matching pair receipts and original clocks. Count failed/censored branches. Stop on failures. Two physical cores and 8 GiB parent process-tree RSS per lane, 32 lanes maximum, two simultaneous startups.",
             analysis="Two shared seed repeats for both actions. Report terminal paired differences per defender with an original opening-seed clustered bootstrap. This is a development corpus; no promotion, example selection by results, or claim of strength. A fitted successor needs independently generated positions and full games.")
    jobs = []
    for index,case in enumerate(cases.values()):
        assert case["index"]==index and len(set(case["actions"]))==2
        for repeat in range(p["repeats"]):
            seed = 206116301 + 8*index + 2*repeat
            for action in range(2):
                jobs.append(dict(parent=index,action=action,opponent=case["opponent"],repeat=repeat,seed=seed))
    random.Random(206118901).shuffle(jobs)
    pilots = []
    for opponent,side in (("release","white"),("misty-resolve","black")):
        first = next(c for c in cases.values() if c["side"]==side and c["opponent"]==opponent)
        pilots.extend(j for j in jobs if j["parent"]==first["index"] and j["repeat"]==0)
    assert len(pilots)==4
    p["jobs"]=[dict(**j,index=i) for i,j in enumerate([*pilots,*[j for j in jobs if j not in pilots]])]
    # Reuse the already qualified match and continuation dependencies; preserve the actor byte-for-byte.
    base=read(ROOT/"benchmarks/plans/sketch5-whole-policy-returns-2026-11-16-v1.json")
    inherited = {k:v for plan in (base,prior) for k,v in plan["hashes"].items() if k.startswith(("research/","benchmarks/","scripts/","vendor/"))}
    assert all(sha(ROOT/k)==v for k,v in inherited.items())
    p["remoteHashes"]=prior["remoteHashes"].copy()
    sources=[design,p["runner"],"benchmarks/plan_returns/world_search_rpc.py",
             "benchmarks/plan_returns/hybrid_intervention_worker.py","benchmarks/plan_returns/hybrid_intervention_origins.py",
             str(Path(__file__).resolve().relative_to(ROOT))]
    sources.extend(str(f.relative_to(ROOT)) for f in (ROOT/discovery).rglob("*.json"))
    p["hashes"]={**inherited,**{k:sha(ROOT/k) for k in sources}}
    save(destination,p)
    print(f"Registered {len(cases)} positions and {len(jobs)} continuations.")


if __name__=="__main__":
    with compute_slot("register private on-policy continuations"):
        register()
