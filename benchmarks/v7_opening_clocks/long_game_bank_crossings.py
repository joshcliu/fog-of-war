"""Measure when the starting bank runs down in the same long Greek Gift games."""
from statistics import median

from benchmarks.v7_opening_clocks.phase_profile import (
    ARCHIVE, OUT, ROOT, clocks, compute_slot, hash_file, read, save,
)


def summarize():
    manifest = {r["id"]: r for r in read(ARCHIVE / "manifest.json")["games"]}
    games = []
    for row in read(ARCHIVE / "selection.json"):
        side = "white" if row["white"] == "Greek Gift" else "black"
        if row[side + "Version"] != 30:
            continue
        entry = manifest[row["id"]]
        path = ROOT / entry["path"]
        assert hash_file(path) == entry["sha256"]
        replay = read(path)
        assert replay["id"] == row["id"] and replay[side] == "Greek Gift"
        turns = clocks(replay, side)
        if len(turns) >= 60:
            games.append((row["id"], turns[:60]))

    by_threshold = []
    for seconds in (90, 60, 30, 16):
        first = {}
        for game_id, turns in games:
            first[game_id] = next((n for n, turn in enumerate(turns, 1) if turn["bank"] < seconds), None)
        observed = [n for n in first.values() if n is not None]
        by_threshold.append(dict(seconds=seconds, crossed=len(observed),
                                 medianFirstMove=median(observed), firstMoveByGame=first))

    bands = []
    for start in range(0, 60, 5):
        typical = [median(t["elapsed"] for t in turns[start:start + 5]) for _, turns in games]
        banks = [turns[start]["bank"] for _, turns in games]
        bands.append(dict(firstMove=start + 1, lastMove=start + 5,
                          medianPerGameElapsed=median(typical), medianStartingBank=median(banks)))
    save(OUT / "long-game-bank-crossings.json", dict(games=len(games), thresholds=by_threshold, bands=bands))


if __name__ == "__main__":
    with compute_slot("Measure first bank crossings in the same long Greek Gift games"):
        summarize()
