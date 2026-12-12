"""Measure action-following private reveals on development games only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot

# Canonical board: lowercase opponents, upper-case own pieces. An own piece
# on a newly visible square is predictable from our own move.
CLASSES = "-pnbrqkO"


def identity(symbol, white):
    if not white:
        symbol = symbol.swapcase()
    return "O" if symbol.isupper() else symbol


def reveal_targets(before, after):
    """Post-action labels, never available to the pre-action actor."""
    return [(i, new) for i, (old, new) in enumerate(zip(before, after, strict=True))
            if old == "?" and new != "?"]


def examples(private, counts):
    white = private["side"] == "white"
    views = private["observations"]
    memory = {}
    for ply, view in enumerate(views):
        if (ply % 2 == 0) == white:
            decision = private["decisions"][str(ply)]
            if decision["teacher"]:
                assert private["ownMoves"][str(ply)] == decision["move"]
                counts["decisions"] += 1
                if ply + 1 == len(views):
                    counts["missingPostView"] += 1
                else:
                    rows = reveal_targets(view, views[ply + 1])
                    counts["withPostView"] += 1
                    counts["hiddenSquareOpportunities"] += view.count("?")
                    counts["movesWithReveal"] += bool(rows)
                    counts["emergencyWithReveal"] += bool(rows) and decision["source"] == "emergency"
                    for sq, char in rows:
                        phase = min(ply // 20, 3)
                        cell = (sq if white else sq ^ 56, phase)
                        last_char, last_ply = memory.get(sq, ("?", -1))
                        age = ply - last_ply
                        bucket = 0 if last_ply < 0 else 1 if age <= 4 else 2 if age <= 12 else 3
                        yield cell, (last_char, bucket), identity(char, white), ply
        for sq, symbol in enumerate(view):
            if symbol != "?":
                memory[sq] = identity(symbol, white), ply


def probability(counts, label, prior, mass):
    return (counts[label] + mass * prior) / (counts.total() + mass)


def analyze(collection):
    plan = json.loads((collection / "protocol.json").read_bytes())
    specs = [s for s in plan["games"] if s["split"] == "train"][:96]
    assert len(specs) == 96 and len({s["family"] for s in specs}) == 96
    counts = {arm: Counter() for arm in ("fit", "probe")}
    global_counts, by_cell, by_history = Counter(), defaultdict(Counter), defaultdict(Counter)
    metrics = defaultdict(Counter)
    labels = {arm: Counter() for arm in counts}
    game_effects = []
    for i, spec in enumerate(specs):
        folder = collection / f"game-{spec['index']:04d}"
        result = json.loads((folder / "result.json").read_bytes())
        assert result["spec"] == spec and result["audit"]["passed"]
        arm = "fit" if i < 64 else "probe"
        game = Counter()
        for side in ("white", "black"):
            if spec["opponent"] != "selfplay" and (side == "white") != spec["teacherWhite"]:
                continue
            path = folder / f"{side}-private.json"
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == result["files"][path.name]
            for cell, history, label, ply in examples(json.loads(raw), counts[arm]):
                assert label in CLASSES
                labels[arm][label] += 1
                key = cell, history
                if arm == "fit":
                    global_counts[label] += 1
                    by_cell[cell][label] += 1
                    by_history[key][label] += 1
                    continue
                base = probability(global_counts, label, 1 / len(CLASSES), len(CLASSES))
                square = probability(by_cell[cell], label, base, 16)
                recall = probability(by_history[key], label, square, 16)
                groups = ["all"]
                if ply >= 40:
                    groups.append("ply40Plus")
                if label in "pnbrqk":
                    groups.append("opponentPiece")
                if history[0] != "?":
                    groups.append("seenEarlier")
                for totals in [game, *(metrics[g] for g in groups)]:
                    totals["n"] += 1
                    totals["squareNll"] -= math.log(square)
                    totals["recallNll"] -= math.log(recall)
        if arm == "probe" and game["n"]:
            game_effects.append((game["squareNll"] - game["recallNll"]) / game["n"])
    for totals in metrics.values():
        for name in ("squareNll", "recallNll"):
            totals[name] /= totals["n"]
    return dict(collection=plan["id"] if "id" in plan else collection.name,
                dataRole="training families only, descriptive development probe",
                fitFamilies=[s["family"] for s in specs[:64]], probeFamilies=[s["family"] for s in specs[64:]],
                moves=counts, revealedIdentities=labels, perRevealedSquare=metrics,
                probeGamesWithLowerRecallNll=sum(g > 0 for g in game_effects),
                probeGamesScored=len(game_effects), smoothingPriorCount=16,
                scriptSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collection", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with compute_slot("private-reveal-training-probe"):
        report = analyze(args.collection)
        with args.output.open("x") as handle:
            json.dump(report, handle, indent=2, allow_nan=False)
            handle.write("\n")
