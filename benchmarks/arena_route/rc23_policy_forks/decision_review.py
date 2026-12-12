"""Describe the policy competitors and the played continuations in a completed RC23 study."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys


def read(path):
    with (gzip.open(path, "rt") if path.suffix == ".gz" else path.open()) as f:
        return json.load(f)


def review(directory):
    decision = read(directory / "decision.json")
    counts = Counter()
    comparisons = Counter()
    timing = []
    policy_differences = []
    starting_policy_gaps = []
    changed = []
    rows = [json.loads(line) for line in (directory / "closed.jsonl").read_text().splitlines()]
    for row in rows:
        parent = directory / "lab-build" / f"origin-{row['pair']:02d}-{row['color']}"
        prefix = read(parent / "prefix.json.gz")
        for step in prefix["trace"]:
            if step["side"] != row["color"] or not step.get("pairedAuditSearch"):
                continue
            counts["auditedSearches"] += 1
            if not step["policyRivalAvailable"]:
                counts["noRival"] += 1
                continue
            rival = step["pairedAlternative"]
            if step["strategy"].get(rival, 0) > 0:
                counts["rivalInPurifiedSupport"] += 1
            else:
                counts["rivalOnlyInRawSupport"] += 1
            counts["withPrivateMismatch"] += bool(step["pairedMismatch"])

        events = {ev["seq"]: ev for ev in row["events"]}
        for f in sorted(parent.glob("decision-*.json")):
            work = read(f)
            if work["incomplete"]:
                continue
            a = work["answers"]["paired"]
            b = work["answers"]["independent"]
            comparisons["complete"] += 1
            comparisons["targetedCoverage"] += all(a["resolvedAfter"])
            comparisons["ordinaryCoverage"] += all(b["resolvedAfter"])
            comparisons["directed"] += a["directUsed"]
            comparisons["positivePurifiedRival"] += a["purifiedBBefore"] > 0
            comparisons["stockUtilityBelowRival"] += a["moveAValueBefore"] < a["moveBValueBefore"]
            comparisons["bothKeptStock"] += a["move"] == b["move"] == a["stockMove"]
            comparisons["sameNewMove"] += a["move"] == b["move"] != a["stockMove"]
            comparisons["differentMoves"] += a["move"] != b["move"]
            if a["directUsed"]:
                seconds = a["workMicros"] / 1_000_000
                timing.append(seconds)
                comparisons["directedOverProductionMaximum"] += seconds > .50
                a_gap = a["policyAAfter"] - a["policyBAfter"]
                b_gap = b["policyAAfter"] - b["policyBAfter"]
                policy_differences.append(abs(a_gap - b_gap))
                starting_policy_gaps.append(abs(a["rawPolicyGap"]))
                comparisons["differentStockStrictlyAheadOfRival"] += (a_gap > 0) != (b_gap > 0)
            elif a["leverage"] <= 1e-12:
                comparisons["noPositiveInfluence"] += 1
                comparisons["zeroReplyProbabilityOnChosenWitness"] += a["rawReplyProbability"] == 0
            else:
                comparisons["positiveInfluenceBelowGap"] += 1
            seq = int(f.stem.split("-")[1])
            if seq not in events:
                continue
            event = events[seq]
            folder = parent / f"event-{seq:04d}"
            info = read(folder / "origin.json")
            expected = a["proposal"]["reply"]
            next_replies = {}
            for move in set(event["moves"].values()):
                replies = Counter()
                for tail in sorted(folder.glob(f"tail-*-{move}.json.gz")):
                    frames = read(tail)["frames"]
                    replies[frames[1]["move"] if len(frames) > 1 else "terminal"] += 1
                next_replies[move] = dict(replies)
            changed.append(dict(parent=parent.name, color=row["color"], turn=seq, moves=event["moves"],
                                rival=a["proposal"]["moveB"], purifiedRival=a["purifiedBBefore"],
                                rawRival=a["policyBBefore"], stockRaw=a["policyABefore"],
                                stockUtility=a["moveAValueBefore"], rivalUtility=a["moveBValueBefore"],
                                boardWeight=a["rootSolverWeight"], reply=expected, replyProbability=a["rawReplyProbability"],
                                gap=a["utilityGap"], possibleSwing=a["leverage"], directed=a["directUsed"],
                                commonSeconds=info["commonDebit"], nextReplies=next_replies, deltas=event["deltas"]))
    if (comparisons["complete"] != decision["counts"]["complete"] or len(changed) != decision["decisionsForked"]
            or comparisons["directed"] != decision["counts"].get("direct", 0)):
        raise ValueError("Decision review and sealed ledger differ")
    return dict(searches=dict(counts), comparisons=dict(comparisons),
                medianDirectedSeconds=median(timing) if timing else None,
                medianRawPolicyGapWhenDirected=median(starting_policy_gaps) if starting_policy_gaps else None,
                medianDirectedVsOrdinaryAbsolutePolicyGapDifference=median(policy_differences) if policy_differences else None,
                changed=changed)


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2, sort_keys=True))
