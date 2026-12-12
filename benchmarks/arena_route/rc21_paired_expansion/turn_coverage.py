"""Summarize already-played audit decisions by own move number, checking every trace."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


def phase(decision):
    for end, name in ((1, "1"), (5, "2-5"), (10, "6-10"), (20, "11-20")):
        if decision <= end:
            return name
    return "21+"


def by_move(directory):
    decision = json.loads((directory / "decision.json").read_text())
    ledger = (directory / "field/verified.jsonl").read_bytes()
    fingerprint = hashlib.sha256(ledger).hexdigest()
    if fingerprint != decision["ledgerSHA256"]:
        raise ValueError("The completed game ledger differs from the decision receipt")
    stats = defaultdict(Counter)
    histories = defaultdict(set)
    for line in ledger.splitlines():
        game = json.loads(line)
        stem = f"{game['arm']}-{game['pair']:03}-{game['color']}.candidate.jsonl"
        trace = (directory / "field" / game["panel"] / "metrics" / stem).read_bytes()
        if hashlib.sha256(trace).hexdigest() != game["audit"]["metricsSHA256"]:
            raise ValueError(f"Private search trace differs for {stem}")
        seen = set()
        for line in trace.splitlines():
            row = json.loads(line)
            group = phase(row["decision"])
            bucket = stats[group]
            bucket["turns"] += 1
            bucket["eligible"] += bool(row.get("pairedEligible"))
            bucket["mismatches"] += bool(row.get("pairedMismatch"))
            bucket["commonReplies"] += row.get("pairedCommonReplies", 0)
            bucket["mismatchedReplies"] += row.get("pairedMismatchReplies", 0)
            if row.get("pairedMismatch"):
                seen.add(group)
                histories[group].add(row["pairedOwnHistory"])
        for group in seen:
            stats[group]["gamesWithMismatch"] += 1
    for group, bucket in stats.items():
        bucket["distinctPrivateHistoriesWithMismatch"] = len(histories[group])
    if sum(s["mismatches"] for s in stats.values()) != decision["total"]["mismatchTurns"]:
        raise ValueError("Per-turn counts differ from the sealed audit")
    return {"ledgerSHA256": fingerprint, "byOwnDecision": dict(stats)}


if __name__ == "__main__":
    print(json.dumps(by_move(Path.cwd()), indent=2))
