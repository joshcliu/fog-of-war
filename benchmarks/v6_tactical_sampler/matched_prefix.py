"""Compare the shared move prefix of matches with the same seed, color and opponent."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v6_risk_reconciliation.review import audit as review_endings


def read_decisions(directory, color):
    path = directory / (color + ".jsonl.gz")
    if not path.exists():
        return {}
    with gzip.open(path, "rt") as stream:
        return {row["decision"]: row for row in map(json.loads, stream)}


def moves_played(directory):
    with gzip.open(directory / "replay.json.gz", "rt") as stream:
        return [frame["move"] for frame in json.load(stream)["frames"][1:]]


def compare(directory):
    plan = json.loads((directory / "protocol.json").read_bytes())
    pairs = []
    for seed in range(plan["firstSeed"], plan["firstSeed"] + plan["pairs"]):
        for color in ("white", "black"):
            seat = int(color == "black")
            tactical = directory / "match" / f"tactical-{seed}-{color}"
            current = directory / "match" / f"current-{seed}-{color}"
            specs = [json.loads((path / "spec.json").read_bytes()) for path in (tactical, current)]
            for key in ("whiteSeed", "blackSeed", "seed", "color"):
                assert specs[0][key] == specs[1][key]
            tm, cm = moves_played(tactical), moves_played(current)
            rows = read_decisions(tactical, color)
            first = next((i for i, (a, b) in enumerate(zip(tm, cm)) if a != b), None)
            # At the first different move the two players still received the same
            # board observations up to, and including, that decision.
            end = min(len(tm), len(cm)) if first is None else first + 1
            swaps = []
            missing = []
            for i in range(seat, end, 2):
                row = rows.get(i // 2 + 1)
                if row is None:
                    missing.append(i)
                    continue
                assert row["move"] == tm[i]
                if row.get("tacticalSwaps", 0):
                    swaps.append(i)
            leader = None if first is None else ("candidate" if first % 2 == seat else "v6")
            divergence = {}
            if first is not None:
                actor = ("white", "black")[first % 2]
                for label, folder, moves in (("tactical", tactical, tm), ("current", current, cm)):
                    trace = rows if folder == tactical and actor == color else read_decisions(folder, actor)
                    entry = trace.get(first // 2 + 1)
                    if entry is not None:
                        assert entry["move"] == moves[first]
                        divergence[label] = {key: entry.get(key) for key in
                                             ("move", "strategy", "iterations", "bank", "decisionSource")}
            if missing:
                event = "missing focal trace on shared prefix"
            elif first is None:
                event = "no differing move on shared prefix"
            elif not swaps:
                event = "diverged before any recorded swap"
            elif swaps[0] == first:
                event = "first swap at divergence"
            else:
                event = "first swap before divergence"
            pairs.append(dict(seed=seed, color=color, firstDifferentPly=first,
                              firstDifferentSeat=leader, sharedHistorySwapPlies=swaps,
                              missingDecisionPlies=missing, category=event,
                              firstDifferentSearch=divergence))
    endings = {}
    for arm in plan["arms"]:
        examined = review_endings(directory, "match", arm)
        focal = [r for r in examined["gamesReviewed"] if r.get("focalLost")]
        for case in focal:
            trace = read_decisions(directory / "match" / case["id"], case["losingSeat"])
            final = trace.get(case["ply"] // 2 + 1, {})
            for field in ("freshWorlds", "carriedWorlds", "sampleCandidates", "tacticalSwaps", "positions"):
                case[field] = final.get(field)
        endings[arm] = dict(summary=examined["panels"]["focalLosses"], losses=focal)
    return dict(matchedFixtures=len(pairs), sharedPrefixCounts=dict(Counter(r["category"] for r in pairs)),
                firstDifferentSeat=dict(Counter(r["firstDifferentSeat"] or "neither" for r in pairs)),
                fixtures=pairs, endings=endings)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    result = compare(directory)
    with (directory / "matched-prefix-review.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result["sharedPrefixCounts"]))
