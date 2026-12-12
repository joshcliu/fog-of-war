"""Join frozen choices to previously played matched outcomes at both actions."""
from pathlib import Path
import random
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def score(plan):
    out = ROOT/plan["output"]
    seals = read(out/"sealed.json")
    evidence = ROOT/read(ROOT/plan["base"])["output"]/"terminal-audit.json"
    assert sha(evidence)==plan["pairedOutcomesSha256"]
    cases = read(evidence)["cases"]
    assert len(seals)==len(cases)==len(plan["inputs"])
    groups = {}
    for i, previous in enumerate(cases):
        path = out/f"case-{i:03d}/choice.json"
        assert sha(path)==seals[str(i)]
        row = read(path)
        request = read(ROOT/plan["inputs"][i])
        assert previous["index"]==row["index"]==i
        assert previous["origin"]==row["origin"]==request["origin"]
        assert previous["panel"]==row["panel"]==request["panel"] and request["actions"]==row["actions"]
        assert 0 <= row["mixed"] <= 1 and row["average"] in (0,1)
        groups.setdefault(row["panel"],[]).append((row,previous))
    panels = {}
    for label, rows in groups.items():
        arms = ("mixed","average","original")
        def gain(row,old,op,arm):
            p = 0. if arm=="original" else row[arm]
            first,second = old["points"][op]
            return (1-p)*first+p*second
        opponents = ("release","misty-resolve")
        totals = {op:{arm:sum(gain(r,s,op,arm) for r,s in rows) for arm in arms} for op in opponents}
        differences = {}
        for ctrl in arms[1:]:
            deltas = [sum(gain(r,s,o,"mixed")-gain(r,s,o,ctrl) for o in opponents)/8 for r,s in rows]
            rng = random.Random(plan["seed"]+9)
            boot = sorted(mean(rng.choices(deltas,k=len(rows))) for _ in range(10000))
            differences[ctrl] = dict(effect=mean(deltas), paired95=[boot[249],boot[9749]])
        passed = all(t["mixed"] > max(t["original"],t["average"]) for t in totals.values()) and all(
            v["paired95"][0]>0 for v in differences.values())
        panels[label] = dict(points=totals,maxPointsPerOpponent=4*len(rows), openings=len(rows),
            mixedPositions=sum(0<r["mixed"]<1 for r,_ in rows), abstentions=sum(not r["fens"] for r,_ in rows),
            severalKingSquares=sum(len(r["groups"])>1 for r,_ in rows),effects=differences, passed=passed)
    return dict(panels=panels,qualifiesForFreshTesting=panels["transfer"]["passed"],sealed=sha(out/"sealed.json"))


if __name__=="__main__":
    p=read(sys.argv[1])
    with compute_slot("score frozen king-location policies on both terminal continuations"):
        result=score(p)
        target=ROOT/p["output"]/"paired-results.json"
        if target.exists(): assert read(target)==result
        else: save(target,result)
        print(result["panels"]["transfer"])
