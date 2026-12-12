"""Reconcile independent-pool decisions with archived native choices and paired games."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import median
import numpy as np

from benchmarks.v6_contingent_escape.fork_panel import read, grade


def audit(folder):
    protocol = read(folder/"protocol.json")
    assert (folder/"protocol.json").read_bytes() == Path("benchmarks/plans",protocol["id"]+".json").read_bytes()
    before = {r["folder"]:r for r in read(Path(protocol["roster"]))}
    after = read(folder/"sealed-choices.json")
    reviewed = read(folder/"graded.json")
    assert len(before) == len(after) == len(reviewed) == 216
    result = read(folder/"result.json")
    assert result["sealedSHA256"] == hashlib.sha256((folder/"sealed-choices.json").read_bytes()).hexdigest()
    differences = []
    faults = []
    scores = Counter()
    risks = Counter()
    changed = []
    counts = []
    for r, archived in zip(after, reviewed, strict=True):
        old = before.pop(r["folder"])
        assert r["decisionHash"] == old["decisionHash"]
        points = np.asarray(archived["pairs"])
        assert points.shape == (4,2)
        scores["native"] += points[:,0].sum()
        scores["chosen"] += points[:,int(r["switch"])].sum()
        if not r["audited"]:
            assert not r["switch"]
            faults.append(dict(folder=r["folder"],error=r["error"]))
            continue
        source = read(Path(r["folder"])/"decision.json")
        assert r["pool"] == source["row"]["positions"]
        assert r["sample"] == min(r["pool"],64)
        counts.append(r["drawDistinctFens"])
        p=[]
        for move, v in zip(r["moves"],r["values"],strict=True):
            a=r["actions"][move]
            assert 0<=a["immediate"]<=a["forcedByNext"]<=a["failedUnderPlan"]<=a["worlds"]==r["sample"]
            p.append((1+v)*(a["failedUnderPlan"]-a["immediate"])/a["worlds"])
        switch=(p[0]-p[1])>.02+max(0,r["values"][0]-r["values"][1])
        assert switch == r["switch"] == archived["switch"]
        if any(x>0 for x in old["penalties"]): risks["carried"]+=1
        if any(x>0 for x in p): risks["independent"]+=1
        if any(a["immediate"] for a in old["actions"].values()):risks["carriedOneReply"]+=1
        if any(a["immediate"] for a in r["actions"].values()):risks["independentOneReply"]+=1
        if any(a["failedUnderPlan"]>a["forcedByNext"] for a in r["actions"].values()):risks["privateChoiceCost"]+=1
        if switch:
            assert grade(r)==archived
            changed.append(dict(folder=r["folder"],moves=r["moves"],delta=points[:,1].sum()-points[:,0].sum(),
                                priorPenalty=old["penalties"],independentPenalty=p,points=points.sum(axis=0).tolist()))
        differences.append(points[:,int(switch)].mean()-points[:,0].mean())
    assert not before and len(faults)==result["invalidEndpoints"] and len(changed)==result["switches"]
    for k,src in (("chosen","candidate"),("native","native")):assert scores[k]==result["points"][src]
    report=dict(points=scores, calibrationCases=len(counts), medianDistinctFens=median(counts) if counts else None,
                mechanism=risks, changed=changed, invalid=faults, panelScore=result["openingBalancedGain"],
                panelInterval=result["paired95"],qualified=result["eligibleForPlaying"],
                allocation=read(folder/"allocation.json").get("lanes"))
    with (folder/"independent-audit.json").open("x") as f:
        json.dump(report,f,indent=2)
        f.write("\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("allocation","invalid","changed")}))
    print("changes",len(changed),"errors",len(faults))


if __name__=="__main__":
    import sys
    audit(Path(sys.argv[1]))
