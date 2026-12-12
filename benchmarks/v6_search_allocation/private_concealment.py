"""Estimate whether a rival can distinguish two moves using only the acting seat's roots."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
from pathlib import Path
import random
from statistics import mean

from benchmarks.overflow_fork.family import referee


@lru_cache(maxsize=32768)
def rival_view(fen, action):
    board = referee.FowBoard(fen)
    board.push(board.parse_uci(action))
    # A root FEN has no repetition transcript. All other board terminal rules apply.
    if referee.outcome(board, Counter()) is not None:
        return None
    return referee.observation(board, board.turn)


def predict(packet):
    actions = (packet["row"]["move"], packet["row"]["pairAlternative"])
    assert actions[0] != actions[1]
    counts = Counter()
    weights = Counter()
    for fen, weight in packet["weightedSearchRoots"]:
        assert math.isfinite(weight) and weight >= 0
        a, b = (rival_view(fen, action) for action in actions)
        key = "terminal" if a is None or b is None else "same" if a == b else "different"
        counts[key] += 1
        weights[key] += weight
    live = counts["same"] + counts["different"]
    mass = weights["same"] + weights["different"]
    return dict(actions=actions, roots=dict(counts), reach=dict(weights),
                uniform=counts["same"] / live if live else None,
                weighted=weights["same"] / mass if mass else None)


def evaluate(rows):
    openings = sorted({row["opening"] for row in rows})
    for row in rows:
        others = [r["observedSame"] for r in rows if r["opening"] != row["opening"]]
        row["base"] = mean(others)
    scores = {}
    for name in ("uniform", "weighted"):
        eligible = [r for r in rows if r[name] is not None]
        gains = defaultdict(list)
        for r in eligible:
            y = r["observedSame"]
            gains[r["opening"]].append((r["base"] - y)**2 - (r[name] - y)**2)
        available = sorted(gains)
        rng = random.Random(514941)
        samples = sorted(mean(x for key in rng.choices(available, k=len(available)) for x in gains[key])
                         for _ in range(2000))
        scores[name] = dict(n=len(eligible), openings=len(available),
                            brier=mean((r[name] - r["observedSame"])**2 for r in eligible),
                            constantBrier=mean((r["base"] - r["observedSame"])**2 for r in eligible),
                            gainBootstrap95=[samples[49], samples[1949]],
                            correctAtHalf=sum((r[name] >= 0.5) == r["observedSame"] for r in eligible),
                            confidentWrong=[r["id"] for r in eligible
                                            if abs(r[name] - r["observedSame"]) >= 0.8])
    return dict(origins=len(rows), openings=len(openings),
                observedSame=sum(r["observedSame"] for r in rows), scores=scores, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel", type=Path)
    parser.add_argument("audit", type=Path)
    args = parser.parse_args()
    rows = []
    for path in sorted((args.panel / "pilot").glob("*/decision.json")):
        packet = json.loads(path.read_text())
        rows.append(dict(id=path.parent.name, **predict(packet)))
    # Only now read the rival's true private packets and opening groups for scoring.
    audit = defaultdict(list)
    for pair in json.loads(args.audit.read_text())["rows"]["pilot"]:
        audit[pair["id"]].append(pair)
    assert set(audit) == {r["id"] for r in rows}
    for row in rows:
        pairs = audit[row["id"]]
        assert len(pairs) == 4 and all(p["replyAvailable"] for p in pairs)
        assert all(tuple(p["focalMoves"]) == row["actions"] for p in pairs)
        truth = {p["samePrivateReplyInput"] for p in pairs}
        assert len(truth) == 1
        row["observedSame"] = truth.pop()
        row["opening"] = json.loads((args.panel/"pilot"/row["id"]/"result.json").read_text())["opening"]
    print(json.dumps(evaluate(rows), indent=2))


if __name__ == "__main__":
    main()
