"""Independently aggregate the timed Linux reports and verify their frozen inputs."""
from pathlib import Path
import json
from statistics import mean,median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def audit(plan_file):
    p=read(plan_file);out=ROOT/p["output"]
    assert read(out/"protocol.json")==p and read(ROOT/"results/remote-jobs"/p["id"]/"state.json")["exitCode"]==0
    local=read(out/"pins.json")
    assert local=={**p["remoteHashes"],**p["hashes"]}
    for source,digest in local.items():
        if (ROOT/source).is_file():assert sha(ROOT/source)==digest,source
    runtime=read(out/"runtime.json")
    assert runtime["threads"]==1 and runtime["libraryHash"]==sha(out/"wide-policy.so")
    assert runtime["modelHash"]==local[p["model"]]
    fixtures=read(ROOT/p["fixtures"]);stage_sizes=[];exact=[];timed=[];full=[];checks=[];gaps=[]
    spare=[]
    for i,c in enumerate(fixtures):
        r=read(out/f"fixture-{i:02}.json");assert r["index"]==i
        assert len(set(c["row"]["roots"]))==128==len(set(c["order"]))
        x=r["exact"];t=r["timed"];f=r["fixed"]
        assert x["reason"]=="complete" and [s["n"] for s in f["stages"]]==[32,128]
        a,b=f["stages"];truth=x["stages"][-1]
        for s in t["stages"]:
            j=a if s["n"]==32 else b
            assert s["seconds"]<=.75 and s["values"]==j["values"] and s["choice"]==j["choice"]
        assert t["choice"]==(t["stages"][-1]["choice"] if t["stages"] else 0)
        stage_sizes.append(t["stages"][-1]["n"] if t["stages"] else 0)
        exact.append(x["seconds"]);timed.append(t["seconds"]);full.append(f["seconds"])
        checks.append([a["choice"]==truth["choice"],b["choice"]==truth["choice"],t["choice"]==truth["choice"]])
        g=lambda stage:stage["values"][1]-stage["values"][0]
        gaps.append([abs(g(a)-g(truth)),abs(g(b)-g(truth))])
        with (ROOT/c["folder"]/"candidate.jsonl").open() as stream:
            original=next(v for v in map(json.loads,stream) if v["ply"]==c["row"]["ply"])
        assert original["digest"]==c["row"]["digest"]
        spare.append(original["budgetSeconds"]-original["decisionSeconds"])
    r=read(out/"review.json")
    assert r["finished128"]==stage_sizes.count(128) and r["fixtures"]==len(fixtures)
    assert [r["deep32Correct"],r["widePolicyCorrect"]]==[sum(x[k] for x in checks) for k in (0,2)]
    assert [r["deep32MAE"],r["wideMAE"]]==[mean(g[k] for g in gaps) for k in range(2)]
    assert r["timedMedian"]==median(timed) and r["exactMedian"]==median(exact)
    d=dict(sealedPlan=sha(plan_file),verifiedInputPins=len(local),frozenLinuxLibrary=sha(out/"wide-policy.so"),
           fixtureCount=len(fixtures),nativeOnBudget=stage_sizes.count(0),deep32OnBudget=stage_sizes.count(32),
           wideOnBudget=stage_sizes.count(128),unlimitedWideCorrect=sum(x[1] for x in checks),unlimitedWideMedian=median(full),
           gate=r["passed"],reportHash=sha(out/"review.json"))
    dest=out/"independent-review.json"
    if dest.exists():assert read(dest)==d
    else:save(dest,d)
    # A historical estimate with different runs. Match clocks require a co-resident player.
    slack=dict(origins=len(spare),headroom=spare,medianSeconds=median(spare),
               broadWorkFits=sum(a>=b for a,b in zip(spare,full)),
               method="Recorded source budget minus decision time, compared with standalone Linux work on identical roots.")
    file=out/"historical-headroom.json"
    if file.exists():assert read(file)==slack
    else:save(file,slack)
    print(d)


if __name__=="__main__":
    with compute_slot("audit each frozen independent Linux timing"):
        audit(Path(sys.argv[1]))

