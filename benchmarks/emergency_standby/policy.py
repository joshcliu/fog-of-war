"""Prepare a move from the private view before starting the belief update."""
import random
import time

from benchmarks.misty_resilience import emergency


def prepare(history, legal, recent, seed, end):
    # Replayable per decision. Preparing a backup never draws from search's RNG.
    rng = random.Random(f"fogitos-standby/{seed}/{int(history.side)}/{history.ply}")
    blind = rng.choice(sorted(legal, key=lambda move: move.uci()))
    if time.monotonic() >= end:
        return blind, {"mode": "random-deadline", "evaluated": 0}

    proposed, report = emergency.choose(history, legal, recent, end=end)
    if report["reason"] == "visible royal capture":
        return proposed, {"mode": "royal-capture", "evaluated": 0}
    if not report["completed"]:
        return blind, {"mode": "random-deadline", "evaluated": report["evaluated"]}

    # The existing scorer ranks certain king loss, uncertain visible rays, then
    # material and development. Introduce randomness only inside its best tier.
    best = max(row["rank"] for row in report["scores"])
    tied = [row["move"] for row in report["scores"] if row["rank"] == best]
    selected = rng.choice(tied)
    move = next(move for move in legal if move.uci() == selected)
    return move, {"mode": "private-tactics", "evaluated": len(legal), "ties": len(tied)}
