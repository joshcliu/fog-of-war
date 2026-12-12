"""Descriptive only: how often would a uniform draw include the real king square?

Run from the repo root: python3 -m benchmarks.private_danger.audit_census_width
Conditions on each already collected broad census; does not re-run the solver.
"""
import hashlib
import json
import sys
from contextlib import redirect_stdout
from math import comb
from pathlib import Path

from benchmarks.compute_slot import compute_slot

ROOT = Path(__file__).resolve().parents[2] / "results"
SOURCE = ROOT / "sketch5-private-king-census-2026-11-14-rc1"


def checked(path, digest):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest, path
    return data


def audit():
    receipt = json.loads((ROOT / "private-king-census-rc1-audit.json").read_bytes())
    games = []
    for game in receipt["games"]:
        if game["stage"] != "population":
            continue
        folder = SOURCE / game["game"] / "game"
        frames = json.loads(checked(folder / "replay.json", game["replay"]))["frames"]
        rows = checked(folder / "candidate.jsonl", game["trace"]).splitlines()
        color = game["game"].rsplit("-", 1)[-1]
        king = {"black": "K", "white": "k"}[color]
        totals = {32: 0.0, 128: 0.0}
        count = 0
        for row in map(json.loads, rows):
            census = row.get("privateKingCensus")
            if not (census and row["source"] == "search" and row["roots"]):
                continue
            frame = frames[row["ply"]]
            square = frame["board"].index(king)  # postgame label only
            if frame[color][square] != "?":
                continue
            n = census["sampleSize"]
            k = sum(census[h].get(str(square), 0) for h in ("halfA", "halfB"))
            assert n == sum(sum(census[h].values()) for h in ("halfA", "halfB"))
            for width in totals:
                draws = min(n, width)
                totals[width] += 1 - comb(n-k, draws) / comb(n, draws)
            count += 1
        assert count == game["counts"]["hiddenCompared"] and count > 0
        games.append({"game": game["game"], "turns": count,
                      "coverage": {w: total/count for w, total in totals.items()}})
    assert len(games) == 24 and sum(g["turns"] for g in games) == receipt["counts"]["hiddenCompared"]
    return {"source": SOURCE.name, "weighting": "each game equally, then turns equally within game",
            "eligibleTurns": sum(g["turns"] for g in games),
            "expectedCoverageWithinRecordedCensus": {
                w: sum(g["coverage"][w] for g in games)/len(games) for w in (32, 128)},
            "games": games}


if __name__ == "__main__":
    with redirect_stdout(sys.stderr), compute_slot("read-only retrospective of uniform root widths on archived king censuses"):
        result = audit()
    print(json.dumps(result, indent=2))
