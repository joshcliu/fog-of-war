"""Does Greek Gift's low-clock timing persist immediately after losing a piece?"""
from collections import Counter, defaultdict
from statistics import median

from benchmarks.v7_opening_clocks.phase_profile import ARCHIVE, OUT, ROOT, clocks, compute_slot, hash_file, read, save


def summarize():
    refs = {r["id"]: r for r in read(ARCHIVE / "manifest.json")["games"]}
    groups = defaultdict(list)
    for row in read(ARCHIVE / "selection.json"):
        side = "white" if row["white"] == "Greek Gift" else "black"
        version = row[side + "Version"]
        if version not in (30, 33):
            continue
        ref = refs[row["id"]]
        path = ROOT / ref["path"]
        assert hash_file(path) == ref["sha256"]
        replay = read(path)
        assert replay["id"] == row["id"] and replay[side + "Version"] == version and replay[side] == "Greek Gift"
        own = set("PNBRQK" if side == "white" else "pnbrqk")
        for turn, move in enumerate(clocks(replay, side), 1):
            if turn < 31 or move["bank"] >= 16:
                continue
            ply = move["ply"]
            previous, current = (replay["frames"][p][side] for p in (ply - 1, ply))
            before = Counter(c for c in previous if c in own)
            after = Counter(c for c in current if c in own)
            lost = list((before - after).elements())
            assert sum(after.values()) == sum(before.values()) - len(lost) and len(lost) <= 1
            event = lost[0].upper() if lost else "none"
            error = abs(move["elapsed"] - move["bank"] / 6)
            groups[version].append(dict(game=row["id"], turn=turn, event=event, error=error))
    output = {}
    for version, rows in groups.items():
        def describe(subset):
            return {"turns": len(subset), "games": len({r["game"] for r in subset}),
                    "within100ms": sum(r["error"] <= .1 for r in subset),
                    "medianErrorSeconds": median(r["error"] for r in subset) if subset else None}
        output[version] = {
            "all": describe(rows),
            "afterLoss": describe([r for r in rows if r["event"] != "none"]),
            "afterRookOrQueenLoss": describe([r for r in rows if r["event"] in ("R", "Q")]),
            "afterNoLoss": describe([r for r in rows if r["event"] == "none"]),
            "exceptions": [r for r in rows if r["error"] > .1],
        }
    save(OUT / "late-clock-after-capture.json", {
        "method": "All accepted own turns 31+ starting below 16 seconds, at 180+2. Detect loss solely by comparing our pieces in the two private views either side of the preceding opposing move. An unreturned turn has no accepted time. Compare observed clock charge with bank/6.",
        "versions": output,
    })
    for version, groups in output.items():
        print(version, {k: (s["within100ms"], s["turns"]) for k, s in groups.items() if k != "exceptions"})


if __name__ == "__main__":
    with compute_slot("Audit Greek Gift time after observable captures"):
        summarize()
