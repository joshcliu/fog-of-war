"""Qualify the frozen two-stage private planner under the Sketch5 worker's normal CPU limits."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean,median
import os
import resource
import subprocess
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def run(p):
    out=ROOT/p["output"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    pins={**p["hashes"],**p["remoteHashes"]}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    save(out/"pins.json",pins)
    for var in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[var]="1"
    os.environ["CUDA_VISIBLE_DEVICES"]=""
    from benchmarks.strategic_options.wide_policy_reuse import Reuse
    from benchmarks.strategic_options.paired_width import decide
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    here=Path(__file__).resolve().parent
    src=out/"wide-policy.cpp";lib=src.with_suffix(".so")
    src.write_text((ROOT/p["cpp"]).read_text()+'\n#include "wide_policy_reuse.hpp"\n')
    compile_cmd=["c++","-O3","-std=c++17","-shared","-fPIC","-I",str(here),str(src),"-o",str(lib)]
    subprocess.run(compile_cmd,check=True)
    model=Reuse(lib,ROOT/p["model"])
    save(out/"runtime.json",dict(affinity=sorted(os.sched_getaffinity(0)),virtualLimit=resource.getrlimit(resource.RLIMIT_AS),
         torch=str(torch.__version__),threads=torch.get_num_threads(),libraryHash=sha(lib),sourceHash=sha(src),
         modelHash=sha(ROOT/p["model"]),command=compile_cmd))
    fixtures=read(ROOT/p["fixtures"]); records=[]
    for i,c in enumerate(fixtures):
        row=c["row"];views=c["views"];actions=c["actions"]
        roots=[row["roots"][j] for j in c["order"]]
        reports={}
        for arm in (("timed","exact","fixed") if i%2==0 else ("fixed","exact","timed")):
            if arm=="exact":
                r=decide(model,row,views,actions,roots,monotonic()+60,deep=128)
                assert r["reason"]=="complete"
            else:
                r=model.choose(row,views,actions,roots,monotonic()+(.75 if arm=="timed" else 60),validate=arm=="fixed")
                if arm=="fixed":assert r["stages"][-1]["n"]==128
            reports[arm]=r
        if i<2:
            independent=model.decide(row,views,actions,monotonic()+60,compare=True)
            assert max(abs(a-b) for a,b in zip(independent["values"]["oracle"],reports["exact"]["stages"][-1]["values"],strict=True))<1e-8
        ref=reports["fixed"]["stages"]
        stages=reports["timed"]["stages"]
        for s in stages:
            expected=next(t for t in ref if t["n"]==s["n"])
            assert s["choice"]==expected["choice"] and max(abs(a-b) for a,b in zip(s["values"],expected["values"]))<1e-8
        assert reports["timed"]["choice"]==(stages[-1]["choice"] if stages else 0)
        records.append(dict(index=i,**reports))
        save(out/f"fixture-{i:02d}.json",records[-1])
    def estimate(stage):
        return stage["values"][1]-stage["values"][0]
    errors={"shallowPanel":[],"widePolicy":[]}
    stats=dict(fixtures=len(records),finished128=0,deep32Correct=0,widePolicyCorrect=0)
    for x in records:
        exact=x["exact"]["stages"][-1];a,b=x["fixed"]["stages"]
        stats["deep32Correct"]+=a["choice"]==exact["choice"]
        stats["widePolicyCorrect"]+=x["timed"]["choice"]==exact["choice"]
        stats["finished128"]+=bool(x["timed"]["stages"] and x["timed"]["stages"][-1]["n"]==128)
        for arm,s in zip(errors,(a,b)):errors[arm].append(abs(estimate(s)-estimate(exact)))
    stats.update(deep32MAE=mean(errors["shallowPanel"]),wideMAE=mean(errors["widePolicy"]),
                 timedMedian=median(x["timed"]["seconds"] for x in records),exactMedian=median(x["exact"]["seconds"] for x in records))
    stats["passed"]=stats["finished128"]>=.8*len(records) and stats["timedMedian"]<=.75*stats["exactMedian"] and stats["wideMAE"]<stats["deep32MAE"] and stats["widePolicyCorrect"]>stats["deep32Correct"]
    save(out/"review.json",stats)
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    print(json.dumps(stats),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--plan",type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan)
    with compute_slot(plan["id"]):
        try:run(plan)
        except BaseException as e:
            dst=ROOT/plan["output"]/"failure.json"
            if dst.parent.exists() and not dst.exists():save(dst,dict(error=repr(e)))
            raise

