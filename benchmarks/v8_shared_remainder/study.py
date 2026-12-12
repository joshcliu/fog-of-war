"""Finish never-started fixtures; retain watchdog failures and bound their impact on scores."""
from pathlib import Path
from unittest.mock import patch
import json
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_shared_replies import study as field

shared, forks = field.shared, field.forks


def input_rows(folder):
    return [json.loads(line) for line in (folder/"forks-closed.jsonl").read_text().splitlines()]


def combine(plan, entries):
    recorded = {e["row"]["index"]:e["row"] for e in entries if e["ok"]}
    failed = {e["spec"]:e["error"] for e in entries if not e["ok"]}
    n = len(plan["origins"])
    assert len(recorded)+len(failed)==len(entries)==n
    assert set(recorded).isdisjoint(failed) and set(recorded)|set(failed)==set(range(n))
    rows = list(recorded.values())
    for i in failed:
        spec = plan["origins"][i]
        rows.append(dict(index=i,block=spec["block"],side=spec["side"],enrolled=False,reason="resource failure; outcome unknown"))
    result=field.summarize(rows,plan)
    result["missingOutcomes"] = failed
    # Do not impute a drawn game to a failed worker. Bound every unknown pair by [-1,+1].
    observed_net=result["points"]["after"]-result["points"]["before"]
    result.pop("deltaPerScheduled")
    result.pop("paired95")
    result["deltaBoundsPerScheduled"]=[(observed_net-len(failed))/n,(observed_net+len(failed))/n]
    strata={0:{},1:{}}
    for row in rows:
        delta=0.
        if row["enrolled"]:
            points=field.base.previous.base.points
            delta=points(row["outcomes"]["after"],row["side"])-points(row["outcomes"]["before"],row["side"])
        block=row["block"]
        bounds=strata[block%2].setdefault(block,[0.,0.])
        uncertainty=int(row["index"] in failed)
        bounds[0]+=(delta-uncertainty)/2
        bounds[1]+=(delta+uncertainty)/2
    rng=random.Random(plan["bootstrapSeed"])
    lower,upper=[],[]
    for _ in range(10000):
        sample=[]
        for blocks in strata.values():
            sample.extend(rng.choices(list(blocks.values()),k=len(blocks)))
        lower.append(sum(v[0] for v in sample)/len(sample))
        upper.append(sum(v[1] for v in sample)/len(sample))
    result["paired95AllowingMissing"]=[sorted(lower)[249],sorted(upper)[9749]]
    result["qualifiesForReplication"]=False
    return result


def run(plan,path,out):
    for name,sha in (plan["remoteHashes"]|plan["hashes"]).items():
        assert shared.sha(ROOT/name)==sha,name
    source=ROOT/plan["segmentOne"]
    error=forks.read(source/"failure.json")
    assert error["stage"]=="forks" and error["errors"]
    assert all("Fork family exceeded 24 GiB RSS" in e["error"] for e in error["errors"]),error
    previous=input_rows(source)
    by_index={e["row"]["index"] if e["ok"] else e["spec"] for e in previous}
    directories={int(p.name) for p in (source/"forks").iterdir() if p.is_dir()}
    assert len(by_index)==len(previous) and by_index==directories
    unstarted=sorted(set(range(len(plan["origins"]))) - directories)
    assert set(unstarted)<=set(plan["allowedIndices"]), unstarted
    assert forks.read(source/"qualification/0/receipt.json")["releaseParity"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    field.build(plan,out)
    assert shared.sha(out/"brain")==shared.sha(source/"brain")
    shared.save(out/"admission.json",dict(eligibleIndices=unstarted,previouslyStarted=sorted(directories),
                                          stoppedFamilies=error["errors"]))
    new=[]
    if unstarted:
        allocation=shared.hardware(plan["resources"],len(unstarted))
        lanes=shared.bounded.LANES=allocation["lanes"]
        shared.save(out/"allocation.json",allocation)
        def worker(i,lane):
            folder=out/"forks"/str(i)
            folder.mkdir(parents=True,exist_ok=False)
            cmd=[sys.executable,"-Bu",str(ROOT/"benchmarks/v8_shared_replies/study.py"),str(path),"forks",str(i)]
            proc=field.base.previous.lanes.run_logged(cmd,folder/"worker",lane,timeout=3600)
            if proc["returncode"]:
                raise RuntimeError((folder/"worker/stderr.txt").read_text()[-1200:])
            return dict(ok=True,row=forks.read(folder/"receipt.json"))
        def publish(e):
            with (out/"forks-closed.jsonl").open("a") as f:print(json.dumps(e),file=f)
        new=shared.schedule(unstarted,lanes,worker,publish)
    if len(new)!=len(unstarted) or any(not e["ok"] for e in new):
        shared.save(out/"failure.json",dict(stage="remainder",errors=[x for x in new if not x["ok"]]))
        if len(new)!=len(unstarted):
            raise RuntimeError("remainder stopped early")
    shared.save(out/"result.json",combine(plan,previous+new))


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=forks.read(path)
    with forks.compute_slot(plan["id"]):
        run(plan,path,ROOT/plan["output"])

