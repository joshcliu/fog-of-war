"""Seal paired continuations after private move choices are fixed and audit their qualification."""
import argparse
from collections import Counter
from pathlib import Path
import random
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from benchmarks.submission_composition.study import read,save,sha


def register(plan, out, selected):
    from benchmarks.trajectory_value.register_middlegames import export

    template = read(ROOT/plan["returnTemplate"])
    keys = ("python","payload","nativePython","resources","rosterPlan","branchWallSeconds",
            "wallSeconds","opponents","maxSuffixPlies")
    p = {k:template[k] for k in keys}
    rem = {k:v for k,v in template["remoteHashes"].items() if k.endswith(("manifest.json","fogitos-v5.zip"))}
    records = []
    for e in selected:
        folder = ROOT/e["folder"]
        spec = read(folder/"spec.json")
        frames = read(folder/"replay.json")["frames"]
        ply = e["ply"]
        assert frames[ply+1]["move"]==e["actions"][0] and spec["color"]==e["side"] and spec["seed"]==e["seed"]
        moves = [e["actions"][i] for i in (e["deep"],e["wide"])]
        assert moves[0]!=moves[1]
        records.append((folder,spec,e["opening"].split(),frames,(ply,*moves,dict(
            traceRole="candidate",logDigest=e["digest"],nativeMove=e["actions"][0],rootCounts=[32,128]))))
    orig = str((out/"origins").relative_to(ROOT))
    cases = export(dict(origins=orig),records,rem)
    for c,e in zip(cases.values(),selected,strict=True):
        assert abs(c["rootSeconds"]-e["nativeCharge"]) < 1.e-6
        c["rootSeconds"] += e["seconds"]
        private = read(ROOT/orig/c["id"]/(c["side"]+"-private.json"))
        assert 0 <= c["rootSeconds"] < private["clock"]
    design = read(ROOT/plan["design"])
    base = design["returnSeedBase"]
    jobs = [dict(parent=c["index"],opponent=op,repeat=rep,action=a,seed=base+128*c["index"]+16*oi+2*rep)
            for c in cases.values() for oi,op in enumerate(p["opponents"]) for rep in (0,1) for a in (0,1)]
    random.Random(base).shuffle(jobs)
    pilot = [next(j for j in jobs if j["parent"]==j["repeat"]==0 and j["opponent"]==op and j["action"]==a)
             for op in p["opponents"] for a in (0,1)]
    pins = {k:v for k,v in template["hashes"].items() if Path(k).parts[0] in ("research","vendor","scripts","benchmarks")}
    for f in (Path(__file__).resolve(),out/"selection.json",out/"protocol.json",*sorted((out/"origins").rglob("*.json"))):
        pins[str(f.relative_to(ROOT))] = sha(f)
    for name,h in {**pins,**rem}.items():
        assert sha(ROOT/name)==h,name
    p.update(id=design["branches"],output="results/"+design["branches"],runner=str(Path(__file__).resolve().relative_to(ROOT)),
             cases=cases,jobs=[dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])],
             hashes=pins,remoteHashes=rem,discovery=orig,seedBase=base,repeats=2,
             selectionMissedDeliveries=read(out/"review.json")["deliveryMisses"],design=plan["design"])
    save(out/"returns-plan.json",p)


def run(plan,path):
    from benchmarks.plan_returns import native_ensemble_returns as returns
    original = returns.audit
    def audit(plan,root):
        result=original(plan,root)
        colors=Counter(c["side"] for c in plan["cases"].values())
        result["colors"]=dict(colors)
        result["enoughOrigins"]=result["origins"]>=8 and min(colors["white"],colors["black"])>=3
        result["points"]={op:dict(deep32=cell["reference"], checked128=cell["ensemble"], outOf=cell["outOf"])
                          for op,cell in result["points"].items()}
        result["passedForBudgetedPlayer"] = (result["passedForBudgetedPlayer"] and result["enoughOrigins"]
                                               and plan["selectionMissedDeliveries"]==0)
        return result
    with patch.object(returns,"audit",audit):
        returns.run(plan,path)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--plan",type=Path,required=True)
    path=parser.parse_args().plan.resolve()
    run(read(path),path)
