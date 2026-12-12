"""Audit paired playing outcomes and documented exposure after completing the transfer panel."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys


def review(root):
    if not (root/"summary.json").is_file():
        raise ValueError("Official panel is incomplete")
    ledger = [json.loads(line) for line in (root/"closed.jsonl").read_text().splitlines()]
    matches = {(r["arm"],r["opponent"],r["seed"],r["color"]):r for r in ledger if r["stage"]=="match"}
    assert len(matches)==288
    comparisons = {}
    for arm, parent in (("idle","reserve"),("both","frontier")):
        rows = []
        for (treat,opp,seed,color), candidate in sorted(matches.items()):
            if treat!=arm or opp not in ("frozen","adaptive"):
                continue
            baseline = matches[parent,opp,seed,color]
            stats = candidate["telemetry"+color]
            if (stats["idleCalls"] or stats["workerReports"]!=stats["turns"]
                    or candidate["failedSide"] or baseline["failedSide"]):
                continue
            def moves(row):
                path = root/"match"/row["id"]/"replay.json.gz"
                with gzip.open(path,"rt") as f:
                    return [frame["move"] for frame in json.load(f)["frames"][1:]]
            first, second = moves(candidate), moves(baseline)
            difference = next((i for i,(a,b) in enumerate(zip(first,second)) if a!=b),None)
            delta = candidate["points"]-baseline["points"]
            rows.append(dict(candidate=candidate["id"],baseline=baseline["id"],pointChange=delta,
                             firstDifferentPly=None if difference is None else difference+1,
                             firstDifferentSide=None if difference is None else ("white","black")[difference%2],
                             ownColor=color))
        comparisons[arm] = dict(games=len(rows),sameTerminalPoints=sum(r["pointChange"]==0 for r in rows),
                                improved=sum(r["pointChange"]>0 for r in rows),worse=sum(r["pointChange"]<0 for r in rows),
                                netPoints=sum(r["pointChange"] for r in rows),
                                firstDifferenceByOpponent=sum(r["firstDifferentSide"] is not None
                                                             and r["ownColor"]!=r["firstDifferentSide"] for r in rows),
                                evidence=rows)
    exposures = {}
    for group in ("match","continuation"):
        for arm in ("idle","both","frontier"):
            rows = [r for r in ledger if r["stage"]==group and r["arm"]==arm]
            if not rows:
                continue
            stats = [r["telemetry"+r["color"]] for r in rows]
            exposures[group+"/"+arm] = dict(
                games=len(rows),fullTrace=sum(s["workerReports"]==s["turns"] for s in stats),
                calls=sum(s["idleCalls"] for s in stats),recoveries=sum(s["idleRecovered"] for s in stats),
                seconds=sum(s["idleSeconds"] for s in stats),completedRedirects=sum(s["completedRedirects"] for s in stats))
    failures = Counter()
    for row in ledger:
        if row["failedSide"]:
            failed = row["arm"] if row["color"]==row["failedSide"] else row["opponent"]
            failures[row["stage"]+"/"+failed+"/"+row["reason"]]+=1
    return dict(inactivePairedComparisons=comparisons,exposures=exposures,failures=dict(failures),
                scope="Conditional descriptive comparisons with complete idle-arm telemetry. Parallel search can choose different moves at the same seed.")


if __name__=="__main__":
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
