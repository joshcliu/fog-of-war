"""Count consecutive expensive turns in each game before summarizing across games."""
from itertools import groupby
from statistics import median

from benchmarks.greek_gift_model.prepare_defense import hash_file
from benchmarks.v7_opening_clocks.phase_profile import ARCHIVE, OUT, ROOT, clocks, compute_slot, read, save


def main():
    records = {r["id"]: r for r in read(ARCHIVE / "manifest.json")["games"]}
    games = []
    for row in read(ARCHIVE / "selection.json"):
        side = "white" if row["white"] == "Greek Gift" else "black"
        if row[side + "Version"] != 30:
            continue
        ref = records[row["id"]]
        path = ROOT / ref["path"]
        assert hash_file(path) == ref["sha256"]
        game = read(path)
        assert game["id"] == row["id"] and game[side] == "Greek Gift" and game[side + "Version"] == 30
        costs = [m["elapsed"] for m in clocks(game, side)]
        if len(costs) < 40:
            continue
        early = [s > 5 for s in costs[:10]]
        streak = max((sum(1 for _ in group) for slow, group in groupby(early) if slow), default=0)
        games.append(dict(id=row["id"], side=side, earlyOver5=sum(early), consecutive=streak,
                          lateOver5=sum(s > 5 for s in costs[30:40])))
    groups = {}
    for label in ("all", "white", "black"):
        seats = [r for r in games if label == "all" or r["side"] == label]
        groups[label] = dict(games=len(seats), medianEarlyOver5=median(r["earlyOver5"] for r in seats),
                             medianLateOver5=median(r["lateOver5"] for r in seats),
                             medianLongestRun=median(r["consecutive"] for r in seats),
                             atLeastThreeConsecutive=sum(r["consecutive"] >= 3 for r in seats),
                             atLeastFiveConsecutive=sum(r["consecutive"] >= 5 for r in seats))
    save(OUT / "opening-clock-streaks.json", dict(
        definition="Same v30 arena seats reaching own move 40; charged time strictly over five seconds; early moves 1–10 and late moves 31–40.",
        groups=groups, games=games))
    print(groups)


if __name__ == "__main__":
    with compute_slot("Count consecutive expensive opening moves on the same arena seats"):
        main()
