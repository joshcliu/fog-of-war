"""Grade sealed opponent-memory forecasts using archived decisions and full outcomes."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.grade_rollout_budget import estimate
from benchmarks.submission_composition.study import read,save,sha


def load_labels(plan,cases):
    labels=defaultdict(list)
    pins={}
    for panel,path in plan["method"]["panels"].items():
        archive=read(ROOT/path)
        folder=ROOT/archive["output"]
        assert read(folder/"protocol.json")==archive
        pins[path]=sha(ROOT/path)
        for job in archive["jobs"]:
            name=f"{panel}-{job['parent']}"
            if name not in cases:
                continue
            case=cases[name]
            parent=archive["cases"][str(job["parent"])]
            assert case["side"]==parent["side"] and case["actions"]==parent["actions"]
            branch=folder/f"branch-{job['index']:04d}"
            path=branch/"result.json"
            result=read(path)
            assert result["status"]=="complete" and result["job"]==job and min(result["clocks"])>0
            file=branch/"moves.jsonl"
            moves=[json.loads(s)["move"] for s in file.read_text().splitlines()]
            assert len(moves)==result["plies"] and moves[0]==case["actions"][job["action"]]
            points={"1-0":float(case["side"]=="white"), "0-1":float(case["side"]=="black"), "1/2-1/2":.5}
            labels[name].append(dict(action=job["action"],defender=job["opponent"],repeat=job["repeat"],
                                     seed=job["seed"],receipt=result["receipt"],length=len(moves),
                                     reply=moves[1] if len(moves)>1 else None,points=points[result["result"]],
                                     branch=job["index"],moveFile=sha(file),resultFile=sha(path)))
    return labels,pins


def summarize_arm(arm,rows):
    record={}
    actual=np.array([r["length"] for r in rows])[:,None] <= np.array([2,4,6])
    predicted=np.array([arm["endCounts"][r["action"]] for r in rows])/arm["pairs"]
    record["brier"]=np.mean((predicted-actual)**2,axis=0).tolist()
    record["observed"]=np.mean(actual,axis=0).tolist()
    record["predicted"]=np.mean(predicted,axis=0).tolist()
    reply_rows=[r for r in rows if r["reply"] is not None]
    probs=[arm["replies"][r["action"]].get(r["reply"],0.) for r in reply_rows]
    if probs:
        record["nll"]=float(np.mean(-np.log(np.maximum(probs,1e-8))))
        record["support"]=int(np.count_nonzero(probs))
        record["replyCount"]=len(probs)
    record.update(move=arm["move"],timely=arm["completed"],fixedMove=arm["fixedMove"],elapsed=arm["elapsed"])
    points={}
    for defender in sorted({r["defender"] for r in rows}):
        group=[r for r in rows if r["defender"]==defender]
        points[defender]=float(np.mean([r["points"] for r in group if r["action"]==record["move"]]))
    record["points"]=points
    return record


def grade(path):
    plan=read(path)
    out=ROOT/plan["output"]
    data=ROOT/plan["inputs"]
    seal=read(out/"seal.json")
    assert read(out/"protocol.json")==plan and sha(path)==seal["plan"]
    assert sha(out/"last-sighting-model.json")==seal["model"]
    assert all(sha(ROOT/f)==h for f,h in plan["hashes"].items())
    cases={c["id"]:c for c in read(data/"private.json")}
    assert len({r["opening"] for r in cases.values()})==len(cases)
    labels,pins=load_labels(plan,cases)
    rows={name:{} for name in cases}
    for name,ls in labels.items():
        repeats=4 if cases[name]["panel"]=="middle" else 2
        assert len(ls)==repeats*2*2
        for defender in {r["defender"] for r in ls}:
            seeds=set()
            for repeat in range(repeats):
                pair=[r for r in ls if r["defender"]==defender and r["repeat"]==repeat]
                assert {r["action"] for r in pair}=={0,1} and len(pair)==2
                assert pair[0]["receipt"]==pair[1]["receipt"] and pair[0]["seed"]==pair[1]["seed"]
                seeds.add(pair[0]["seed"])
            assert len(seeds)==repeats
        rows[name]["native"]={"points":{d:float(np.mean([r["points"] for r in ls if r["defender"]==d and r["action"]==0]))
                                        for d in {r["defender"] for r in ls}}}
    memory=[]
    for section,digest in seal["arms"].items():
        source=out/(section+".json")
        assert sha(source)==digest
        for a in read(source):
            assert (section=="oracle")==a["oracle"] and a["pairs"]==plan["method"]["pairs"]
            key=section+"_"+a["mode"]
            assert key not in rows[a["id"]]
            assert all(abs(sum(p.values())-1.)<1e-7 for p in a["replies"])
            rows[a["id"]][key]=summarize_arm(a,labels[a["id"]])
            if a["memoryAudit"] is not None:memory.append(a["memoryAudit"])
    assert set(cases)==set(labels) and all(len(r)==6 for r in rows.values())
    groups={"all":list(rows)}
    groups.update({g:[k for k,c in cases.items() if c["panel"]==g] for g in plan["method"]["panels"]})
    report={}
    rng=plan["method"]["seed"]
    for group,keys in groups.items():
        subset=[rows[k] for k in keys]
        arms={}
        for arm in subset[0]:
            if arm=="native":continue
            entries=[r[arm] for r in subset]
            arms[arm]=dict(brier=np.mean([r["brier"] for r in entries],axis=0).tolist(),
                           observed=np.mean([r["observed"] for r in entries],axis=0).tolist(),
                           predicted=np.mean([r["predicted"] for r in entries],axis=0).tolist(),
                           replyNll=float(np.mean([r["nll"] for r in entries if "nll" in r])),
                           observedReplies=sum(r.get("replyCount",0) for r in entries),
                           supportedReplies=sum(r.get("support",0) for r in entries),
                           timely=sum(r["timely"]>0 for r in entries), medianPairs=float(np.median([r["timely"] for r in entries])),
                           overrides=sum(r["move"] for r in entries),fixedWorkOverrides=sum(r["fixedMove"] for r in entries))
        def gains(a,b):
            nll=[r[b]["nll"]-r[a]["nll"] for r in subset if "nll" in r[a] and "nll" in r[b]]
            return dict(nll=estimate(nll,rng),brier6=estimate([r[b]["brier"][2]-r[a]["brier"][2] for r in subset],rng))
        def points(a,b):
            diffs=[]
            by_def=defaultdict(list)
            for r in subset:
                dif=[]
                for defender,v in r[a]["points"].items():
                    adv=v-r[b]["points"][defender]
                    by_def[defender].append(adv);dif.append(adv)
                diffs.append(np.mean(dif))
            return dict(**estimate(diffs,rng),opponents={k:float(np.mean(v)) for k,v in by_def.items()})
        report[group]=dict(cases=len(subset),arms=arms,oracle=gains("oracle_exact","oracle_cold"),
                           estimateActual=gains("oracle_estimate","oracle_cold"),
                           estimatePrivate=gains("private_estimate","private_cold"),
                           scoreVsNative=points("private_estimate","native"), scoreVsCold=points("private_estimate","private_cold"))
    pooled=report["all"]
    panels=[r for k,r in report.items() if k!="all"]
    mechanism=all(pooled[a][b]["ci95"][0]>0 and min(p[a][b]["mean"] for p in panels)>0
                  for a,b in (("oracle","nll"),("oracle","brier6"),("estimateActual","brier6")))
    points_ok=all(pooled[k]["ci95"][0]>0 and min(min(p[k]["opponents"].values()) for p in panels)>=0
                  for k in ("scoreVsCold","scoreVsNative"))
    latency=all(p["arms"]["private_estimate"]["timely"]>=.9*p["cases"] for p in panels)
    result=dict(mechanismPassed=mechanism,moveGatePassed=mechanism and points_ok and latency,
                groups=report, memoryCounts=np.sum(memory,axis=0).tolist(),grades=rows,
                jobs=sum(len(v) for v in labels.values()),earlyEnds=sum(r["length"]<=6 for v in labels.values() for r in v),
                sourceReceipts=pins,labels=labels,seal=sha(out/"seal.json"),grader=sha(Path(__file__)))
    save(ROOT/"results/local-opponent-memory-review-2026-11-18-v1.json",result)
    print("games",result["jobs"],"early",result["earlyEnds"],"mechanism",mechanism,"score",result["moveGatePassed"])
    for group,g in report.items():
        print(group,g["cases"],g["oracle"],g["scoreVsNative"])


if __name__=="__main__":
    with compute_slot("independent opponent-memory grading"):grade(Path(sys.argv[1]))
