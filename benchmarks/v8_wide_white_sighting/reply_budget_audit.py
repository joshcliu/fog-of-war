"""Measure the existing extra window and forecast quality on two separate archived cohorts."""
import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def search_work(study):
    by_arm = {}
    for line in (study / "match-closed.jsonl").read_text().splitlines():
        event = json.loads(line)
        if not event["ok"]:
            continue
        row = event["row"]
        arm = by_arm.setdefault(row["policy"], Counter())
        arm["games"] += 1
        trace = study / "match" / row["id"] / "white.jsonl.gz"
        if not trace.exists():
            assert row["forfeit"]
            continue
        with gzip.open(trace, "rt") as stream:
            for turn in map(json.loads, stream):
                if turn["decisionSource"] != "search":
                    continue
                arm["decisions"] += 1
                arm["granted"] += turn["growthGrant"] > 0
                arm["grantedSeconds"] += turn["growthGrant"]
                arm["lateNodes"] += turn["growthNodes"]
                arm["turnsWithLateNodes"] += turn["growthNodes"] > 0
                arm["sightingDirectedTurns"] += turn.get("sightDirected", 0) > 0
    return by_arm


def forecasts(study):
    examples = []
    for receipt in sorted((study / "forks").glob("*/receipt.json")):
        row = json.loads(receipt.read_bytes())
        if not row["enrolled"]:
            continue
        plan = json.loads((receipt.parent / "plan.json").read_bytes())
        probs = plan["whiteMoves"]  # Black emitted these before White moved.
        assert abs(sum(probs.values()) + plan["noWhiteReplyMass"] - 1) < 1e-6
        reply = row["white"]
        prob = probs.get(reply["move"], 0.)
        assert abs(prob - reply["forecastForPlayedMove"]) < 1e-8
        # A tied set of uniform-floor predictions cannot all count as top four.
        bounds = ([1 + sum(p > prob for p in probs.values()), sum(p >= prob for p in probs.values())]
                  if prob > 0 else None)
        examples.append(dict(origin=row["index"], actual=reply["move"], probability=prob,
                             rankRange=bounds, recapture=reply["recaptured"],
                             otherCapture=reply["otherCapture"], modeledMass=plan["modeledWhiteMass"]))
    counts = {}
    for k in (1, 2, 4):
        counts[k] = {
            "certain": sum(bool(r["rankRange"] and r["rankRange"][1] <= k) for r in examples),
            "includingBoundaryTies": sum(bool(r["rankRange"] and r["rankRange"][0] <= k) for r in examples)
        }
    return dict(decisions=len(examples), inSupport=sum(r["probability"] > 0 for r in examples),
                medianAssignedProbability=median(r["probability"] for r in examples),
                topK=counts, decisionsByOrigin=examples)


if __name__ == "__main__":
    result = dict(
        partialWhiteSearchWork=search_work(RESULTS / "sketch5-v8-wide-white-sighting-400-2026-11-25-v1"),
        blackExchangeForecasts=forecasts(RESULTS / "sketch5-v8-exchange-plan-2026-11-25-v1"))
    print(json.dumps(result, indent=2))
