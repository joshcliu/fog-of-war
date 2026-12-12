"""Register a prospective terminal test for independently supported native proposals."""
from datetime import datetime,timezone
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

DESIGN="benchmarks/plans/native-ensemble-forced-origins-2026-11-16-v1.json"
NAME="sketch5-native-ensemble-returns-2026-11-16-v1"


def register():
    design=read(ROOT/DESIGN)
    origin=ROOT/"results"/design["id"]
    receipt=read(origin/"review.json")
    assert receipt["sufficient"] and sha(ROOT/DESIGN)==receipt["designSha256"]
    cases=read(origin/"cases.json")
    assert sha(origin/"cases.json")==receipt["originsSha256"] and len(cases)==receipt["selected"]
    assert len(cases)==len({c["opening"] for c in cases.values()})==len({c["originSeed"] for c in cases.values()})
    base=read(ROOT/"results"/design["reserve"]/"protocol.json")
    plan={k:base[k] for k in ("python","payload","nativePython","resources","rosterPlan","resourceProfile",
                              "branchWallSeconds","wallSeconds","gpus","opponents","maxSuffixPlies","remoteHashes")}
    plan.update(id=NAME,output="results/"+NAME,discovery=str(origin.relative_to(ROOT)),cases=cases,
                runner="benchmarks/plan_returns/native_ensemble_returns.py",repeats=2,seedBase=design["seedBase"],
                registeredAt=datetime.now(timezone.utc).isoformat(),design=DESIGN,
                estimand=design["experiment"],selection=design["selection"])
    fresh=[]
    for c in cases.values():
        for rep in (0,1):
            for oi,opponent in enumerate(plan["opponents"]):
                seed=plan["seedBase"]+16*c["index"]+4*rep+2*oi
                for action in (0,1):
                    fresh.append(dict(parent=c["index"],repeat=rep,opponent=opponent,action=action,seed=seed))
    rng=random.Random(plan["seedBase"]+1)
    rng.shuffle(fresh)
    pilots=[]
    for side,opponent in (("white","release"),("black","misty-resolve")):
        origin_index=next(c["index"] for c in cases.values() if c["side"]==side)
        pilots.extend(sorted((j for j in fresh if j["parent"]==origin_index and j["repeat"]==0 and j["opponent"]==opponent),key=lambda j:j["action"]))
    assert len(pilots)==4 and len(fresh)==8*len(cases)
    plan["jobs"]=[dict(**j,index=i) for i,j in enumerate([*pilots,*[j for j in fresh if j not in pilots]])]
    inherited={k:v for k,v in base["hashes"].items() if k.startswith(("research/","benchmarks/","scripts/","vendor/"))}
    assert all(sha(ROOT/k)==v for k,v in inherited.items())
    inputs=[plan["runner"],DESIGN,"benchmarks/plan_returns/native_ensemble_origins.py",
            "benchmarks/plan_returns/register_native_ensemble.py","benchmarks/plan_returns/native_ensemble_replication.py",
            "benchmarks/branch_iteration/audit_planner_returns.py","benchmarks/opponent_portfolio/review.py",
            "benchmarks/plans/native-ensemble-replication-2026-11-16-v1.json",design["qualification"]]
    inputs.extend(str(file.relative_to(ROOT)) for file in origin.rglob("*.json"))
    plan["hashes"]={**inherited,**{k:sha(ROOT/k) for k in inputs}}
    target=ROOT/"benchmarks/plans"/(NAME+".json")
    assert not target.exists()
    save(target,plan)
    print(len(cases),"origins,",len(fresh),"fresh terminal continuations")


if __name__=="__main__":
    with compute_slot("register fresh forced continuations for native ensemble"):
        register()
