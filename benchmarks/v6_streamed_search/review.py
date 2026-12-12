"""Verify raw replay evidence and distinguish unique reused boards from repeat requests."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_streamed_search.study import STRUCTURE,POLICY,grade,packets


def read(path):
    return json.loads(path.read_bytes())


def audit(folder):
    plan=read(folder/"protocol.json")
    assert (folder/"protocol.json").read_bytes()==(ROOT/"benchmarks/plans"/(plan["id"]+".json")).read_bytes()
    version=read(folder/"build.json")
    sha=lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    assert version["sha256"]==sha(folder/"brain")
    for name,digest in version["sources"].items():
        assert sha(folder/"sources"/name)==digest
    report=read(folder/"gate.json")
    assert json.loads(json.dumps(grade(folder,plan["cases"])))==report
    result={}
    for n in (1,2):
        rows=[]
        for i,case in enumerate(plan["cases"]):
            target=folder/f"case-{i}"
            seed,stream=packets(case)
            inputs=read(target/"input.json")
            assert inputs["seed"]==seed and inputs["case"]==case
            assert inputs["cpus"]==sorted(read(folder/"allocation.json")["lanes"][i%len(read(folder/"allocation.json")["lanes"])])
            assert inputs["privateInputSHA256"]==hashlib.sha256(json.dumps([(a,v,b) for a,v,b,_ in stream]).encode()).hexdigest()
            trials=[read(target/f"trial-{j}.json") for j in range(8)]
            assert [(t["workers"],int(t["shadow"])) for t in trials]==[tuple(x) for x in inputs["order"]]
            for r in trials:
                assert r["choice"] in stream[-1][3] and r["seq"]==case["turn"]
                if "expectedPositions" in case: assert r["positions"]==case["expectedPositions"]
                if r["workers"]:
                    assert 0<=r["preparedBoardsUsed"]<=r["finishedBoards"]<=1024
                    assert r["finishedBoards"]==r["scoredEnumeration"]+r["scoredIndexed"]
                    assert r["preparedBoardsUsed"]<=r["rootHits"]
            baseline=[r for r in trials if not r["workers"]]
            normal=[r for r in trials if r["workers"]==n and not r["shadow"]]
            shadow=next(r for r in trials if r["workers"]==n and r["shadow"])
            rows.append(dict(kind=case["kind"],case=i,turn=case["turn"],side=case["side"],
                positions=baseline[0]["positions"],fresh=baseline[0]["freshWorlds"],carried=baseline[0]["carriedWorlds"],
                hits=sum(r["preparedBoardsUsed"] for r in normal),scored=sum(r["finishedBoards"] for r in normal),
                rootUses=sum(r["rootHits"] for r in normal),beforeIndex=sum(r["enumerationHits"] for r in normal),
                readyAtClose=sum(r["readyAtCloseHits"] for r in normal),maxScoreError=shadow["maxScoreError"],
                seconds=median(r["measuredSeconds"] for r in normal),serialSeconds=median(r["measuredSeconds"] for r in baseline),
                moves=[r["choice"] for r in normal],baseMove=baseline[0]["choice"]))
        slow=[r for r in rows if r["kind"]=="slow"]
        ordinary=[r for r in rows if r["kind"]=="ordinary"]
        saving=lambda rs:median(1-r["seconds"]/r["serialSeconds"] for r in rs)
        result[n]=dict(positions=rows,used=sum(r["hits"] for r in rows),finished=sum(r["scored"] for r in rows),
                       slowUsed=sum(r["hits"] for r in slow),slowFinished=sum(r["scored"] for r in slow),
                       slowMedianSaving=saving(slow),ordinaryMedianSaving=saving(ordinary),allMedianSaving=saving(rows))
    return dict(arms=result,selected=report["selected"],checkedTrials=8*len(plan["cases"]))


if __name__=="__main__":
    result=audit(Path(sys.argv[1]))
    print(json.dumps(result,indent=2,allow_nan=False))
