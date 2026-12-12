"""Check complete, matched whole-game scores against the saved package and replay receipts."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def compare(arms, mode, rng):
    records = []
    for key, control in sorted(arms["native"].items()):
        candidate = arms[mode][key]
        a, b = control["moves"], candidate["moves"]
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        if first is None:
            assert a == b and control["points"] == candidate["points"]
        records.append(dict(seed=key[0], color=key[1], control=control["points"], new=candidate["points"],
                            identical=first is None, firstPly=first,
                            candidateMovedFirst=first is not None and ((first%2==0)==(key[1]=="white"))))
    groups = defaultdict(list)
    for row in records:
        groups[row["seed"]].append(row["new"] - row["control"])
    assert len(groups)==12 and all(len(vals)==2 for vals in groups.values())
    delta = np.array([np.mean(vals) for vals in groups.values()])
    draws = rng.choice(delta, (12000,len(delta))).mean(1)
    changes = [r for r in records if not r["identical"]]
    return dict(records=records, netPoints=sum(r["new"]-r["control"] for r in records),
                rate95=np.quantile(draws,[.025,.975]).tolist(),
                identical=len(records)-len(changes), divergent=len(changes),
                candidateFirstDivergences=sum(r["candidateMovedFirst"] for r in changes),
                medianPliesShared=float(np.median([r["firstPly"] for r in changes])) if changes else None)


def audit(path):
    plan=read(path)
    folder=ROOT/plan["output"]
    progress=read(folder/"progress.json")
    before=read(folder/"inputs-before.json")
    assert before == read(folder/"inputs-after.json") and progress["status"]=="complete"
    assert plan == read(folder/"protocol.json")
    compiled=read(ROOT/plan["buildReceipt"])
    gate=read(folder/"gate.json")
    assert compiled["passed"] and gate["model"]==plan["modelSha256"]==compiled["model"]
    assert gate["archive"]==compiled["archive"]==sha(ROOT/plan["archive"])
    assert sha(ROOT/plan["parent"])==plan["parentSha256"]
    assert len(progress["attempts"])==198 and all(v["ok"] for v in progress["attempts"])
    assert {g["id"] for g in progress["games"]}=={g["id"] for g in plan["games"]} and len(progress["games"])==198
    assert read(folder/"startup-audit.json")["initializations"]==396
    per_defender=defaultdict(lambda:defaultdict(dict))
    work=defaultdict(Counter)
    failures=[]
    for spec in plan["games"]:
        game=folder/spec["id"]/"game"
        s=read(game/"summary.json")
        replay=read(game/"replay.json")
        rec=read(game/"audit.json")
        executed=read(game.parent/"execution.json")
        assert rec["passed"] and executed["returncode"]==0 and all(s[k]==v for k,v in spec.items())
        if s["failure"] is not None or replay["reason"]=="Move limit reached":
            failures.append(spec["id"])
        assert replay["id"]==s["id"] and replay["result"]==s["result"] and replay["reason"]==s["reason"]
        side=spec["color"]
        pts=.5 if replay["result"]=="1/2-1/2" else float((replay["result"]=="1-0")==(side=="white"))
        assert pts==s["score"] and len(replay["frames"])==s["plies"]+1
        moves=[f["move"] for f in replay["frames"][1:]]
        if spec["stage"]!="population":
            continue
        mode=spec["mode"]
        pair=per_defender[spec["opponent"]][mode]
        key=(spec["seed"],side)
        assert key not in pair
        pair[key]=dict(moves=moves,points=pts,id=spec["id"])
        work[mode].update(rec["work"])
        work[mode].update(dict(games=1,decisions=rec["decisions"],plies=len(moves)))
    points={}
    paired={}
    counts={}
    for defender, arms in per_defender.items():
        points[defender]={key:sum(g["points"] for g in pairs.values()) for key,pairs in arms.items()}
        counts[defender]={key:dict(Counter(str(g["points"]) for g in pairs.values())) for key,pairs in arms.items()}
        assert points[defender]==gate["results"][defender]["points"]
        paired[defender]={k:compare(arms,k,np.random.default_rng(155437011))
                          for k in ("ordering","value","both")}
    assert not failures
    assert gate["passes"]==all(x["both"]>=15 for x in points.values())
    return dict(games=len(progress["games"]),safety=6,population=192,failures=failures,
                pins=len(before),elapsedSeconds=progress["seconds"],workers=progress["workers"],
                passed=gate["passes"],work=work,points=points,resultCounts=counts,
                pairedVsNative=paired,registeredInteractions=gate["results"],
                plan=sha(path),archive=gate["archive"],model=gate["model"],source=sha(Path(__file__)))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    args=parser.parse_args()
    with compute_slot("verify paired whole-game scores, search work and frozen inputs"):
        review=audit(args.plan.resolve())
        target=ROOT/read(args.plan)["output"]/"local-factorial-audit.json"
        if target.exists():
            assert read(target)==review
        else:
            save(target,review)
        print(review["points"], "advances", review["passed"])
