"""Describe native belief time in the focal frozen-v7 seats of two sealed fields."""
from collections import Counter
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
FIELDS = (
    "sketch5-v7-hidden-reply-field-2026-11-23-v1",
    "sketch5-v7-obscuro-response-field-2026-11-23-v1",
)


def describe(rows):
    known = [row for row in rows if row["seconds"] is not None]
    times = sorted(row["seconds"] for row in known)
    tail = [row for row in known if row["seconds"] > 10]
    games = {row["game"] for row in rows}
    return {
        "games": len(games),
        "decisionsAfterPrefix": len(rows),
        "timed": len(known),
        "untimedBySource": dict(Counter(row["source"] for row in rows if row["seconds"] is None)),
        "over10": len(tail),
        "gamesWithOver10": len({row["game"] for row in tail}),
        "totalSeconds": sum(times),
        "over10Seconds": sum(row["seconds"] for row in tail),
        "p95": times[math.ceil(.95 * len(times)) - 1],
        "p99": times[math.ceil(.99 * len(times)) - 1],
        "tailMedian": median(row["seconds"] for row in tail),
        "max": max(times),
        "tailMoveNumberMedian": median(row["turn"] for row in tail),
        "longByMove": dict(Counter("1-20" if row["turn"] <= 20 else
                                   "21-40" if row["turn"] <= 40 else "41+" for row in tail)),
        "overflowCounterIncreasedOnAdjacentRecord": dict(Counter(str(row["overflowed"]) for row in tail)),
        "over10EndsEmpty": sum(row["after"] == 0 for row in tail),
    }


def main():
    rows = []
    inputs = {}
    for name in FIELDS:
        field = ROOT / "results" / name
        roster = json.loads((field / "match-roster.json").read_text())
        files = sorted((field / "match").glob("*-ordinary-*/spec.json"))
        assert len(files) == 96 and len(roster) == 384
        digest = hashlib.sha256()
        for path in files:
            spec = json.loads(path.read_bytes())
            assert spec["variant"] == "ordinary" and spec in roster
            game = path.parent.name
            seat = spec["color"]
            trace = path.parent / f"{seat}.jsonl.gz"
            digest.update(game.encode() + hashlib.sha256(trace.read_bytes()).digest())
            with gzip.open(trace, "rt") as stream:
                moves = [json.loads(line) for line in stream]
            for i, move in enumerate(moves):
                seq = i + 1
                assert move["decision"] == seq
                if move["decisionSource"] == "prefix":
                    continue
                previous = moves[i - 1] if i else {}
                before = previous.get("overflowUpdates")
                after = move.get("overflowUpdates")
                rows.append({
                    "field": name, "game": game, "seat": seat, "turn": seq,
                    "source": move["decisionSource"], "seconds": move.get("beliefSeconds"),
                    "after": move.get("positions"), "previousDecisionPositions": previous.get("positions"),
                    "overflowed": None if before is None or after is None else after > before,
                })
        inputs[name] = digest.hexdigest()
    timed = [row for row in rows if row["seconds"] is not None]
    tail = sorted((r for r in timed if r["seconds"] > 10), key=lambda r: -r["seconds"])
    result = {
        "scope": "Focal ordinary-v7 seats only. Excludes forced prefixes. Untimed decisions remain unknown. "
                 "Belief timer covers observations and synchronous reserve work; the prior own move can be outside it.",
        "traceDigests": inputs, "all": describe(rows),
        "fields": {name: describe([row for row in rows if row["field"] == name]) for name in FIELDS},
        "tailDecisions": tail,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
