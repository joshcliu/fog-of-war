"""Independently test the relaxed belief filter with an identical-executable control."""
from contextlib import ExitStack
import gzip
import json
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_misty_transfers import study


def schedule(plan, stage):
    if stage=="continuation":
        return []
    rows=[]
    for arm, opponent, pairs in plan["cells"]:
        start=plan["safetySeed"] if stage=="safety" else plan["firstSeed"]
        for i in range(1 if stage=="safety" else pairs):
            for color in ("white","black"):
                rows.append(dict(id=f"{arm}-{opponent}-{start+i}-{color}",arm=arm,opponent=opponent,
                                 seed=start+i,color=color,stage=stage))
    return rows


def freeze(plan,out):
    original=ROOT/plan["frozenParent"]
    shutil.copy2(original/"brain",out/"brain")
    assert study.shared.sha(out/"brain")==plan["remoteHashes"][str((original/"brain").relative_to(ROOT))]
    study.shared.save(out/"qualification.json",dict(executable=study.shared.sha(out/"brain"),
                      originalQualification=study.shared.sha(original/"qualification.json")))


def score(plan, rows, forks):
    assert not forks
    records={(r["arm"],r["opponent"],r["seed"],r["color"]):r for r in rows}
    assert len(records)==len(rows)==len(schedule(plan,"match"))
    panels={}
    for arm,opponent,count in plan["cells"]:
        cell=[records[arm,opponent,plan["firstSeed"]+i,c] for i in range(count) for c in ("white","black")]
        panels[arm+"/"+opponent]=study.shared.stats(cell)
        for r in cell:
            other_color = "black" if r["color"]=="white" else "white"
            for color,mode in ((r["color"],arm),(other_color,opponent)):
                if mode not in ("off","relaxed"):
                    continue
                with gzip.open(ROOT/plan["output"]/"match"/r["id"]/(color+".jsonl.gz"),"rt") as f:
                    trace=[json.loads(line) for line in f]
                verified=[t for t in trace if "relaxOn" in t]
                assert verified or r["failedSide"] or all(t["decisionSource"]=="deadline" for t in trace)
                assert all(bool(t["relaxOn"])==(mode=="relaxed") and not (t["idleOn"] or t["frontierOn"]) for t in verified)
    import random
    direct=[(records["relaxed","off",plan["firstSeed"]+i,"white"]["points"]+
             records["relaxed","off",plan["firstSeed"]+i,"black"]["points"])/2 for i in range(25)]
    rng=random.Random(plan["bootstrapSeed"])
    means=sorted(sum(rng.choices(direct,k=25))/25 for _ in range(10000))
    external={o:panels["relaxed/"+o]["points"]-panels["off/"+o]["points"] for o in ("reserve","adaptive")}
    passes=(sum(direct)*2>=30 and means[249]>.5 and min(external.values())>=-2 and sum(external.values())>0
            and not any(r["failedSide"] for r in rows))
    return dict(panels=panels,paired95=[means[249],means[9749]],populationDifferences=external,
                directPoints=sum(direct)*2, directSeedPairPoints=[2*x for x in direct],
                eligibleForIndependentReplication=passes)


if __name__=="__main__":
    path=Path(sys.argv[1]).resolve()
    plan=json.loads(path.read_text())
    with compute_slot(plan["id"]), ExitStack() as scope:
        scope.enter_context(patch.object(study,"specs",schedule))
        scope.enter_context(patch.object(study,"qualify",freeze))
        scope.enter_context(patch.object(study,"score",score))
        study.run(path,plan)
