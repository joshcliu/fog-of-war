"""Follow each changed move through later private belief updates in paired replays."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_information_cost import clock_cost_forks as study

OUT = study.OUT
base = study.base


def summarize(windows):
    stats = []
    for ordinary, alternative in windows:
        counts = Counter()
        positions = []
        seconds = []
        for before, after in zip(ordinary, alternative, strict=True):
            if "beliefSeconds" in before and "beliefSeconds" in after:
                seconds.append([before["beliefSeconds"], after["beliefSeconds"]])
            if min(before.get("positions", 0), after.get("positions", 0)) > 0:
                positions.append([before["positions"], after["positions"]])
            for arm, item in enumerate((before, after)):
                if "approximateBelief" in item:
                    counts["approxMeasured", arm] += 1
                    counts["approx", arm] += bool(item["approximateBelief"])
                counts["empty", arm] += bool(item.get("empty"))
                counts["standby", arm] += item.get("decisionSource") == "standby"
        stats.append((counts, seconds, positions))
    def totals(key):
        return [sum(counts[key, arm] for counts, _, _ in stats) for arm in (0, 1)]
    all_sizes = [p for _, _, sizes in stats for p in sizes]
    all_costs = [p for _, costs, _ in stats for p in costs]
    return dict(pairs=len(windows), pairedFocalTurns=sum(len(a) for a, _ in windows),
                approximateMeasured=totals("approxMeasured"), approximate=totals("approx"),
                loggedEmpty=totals("empty"), standby=totals("standby"),
                sizedPairs=len(all_sizes), timedPairs=len(all_costs),
                medianBoards=[median(x[arm] for x in all_sizes) for arm in (0, 1)] if all_sizes else None,
                beliefSeconds=[sum(x[arm] for x in all_costs) for arm in (0, 1)])


def audit():
    with base.compute_slot("Audit retained beliefs after private scouting forks"):
        lookup = {r["id"]: r for r in base.read(study.study.OUT / "sealed.json")["cases"]}
        pairs = []
        for r in base.read(OUT / "terminal.json")["rows"]:
            case = lookup[r["id"]]
            arms = []
            for move in (r["ordinary"], r["alternative"]):
                dest = OUT / "forks" / r["id"] / r["opponent"] / str((r["seed"] - 2695320000) % 100)
                path = dest / (move + ".json.gz")
                assert base.hash_file(path) == r["arms"][move]["sha256"]
                with gzip.open(path, "rt") as f:
                    game = json.load(f)
                own = game["trace"][case["ply"] + 2::2]
                assert all(t["side"] == case["side"] for t in own)
                arms.append(own)
            pairs.append(arms)
        windows = {}
        for horizon in (1, 3, 5, 10):
            complete = [(a[:horizon], b[:horizon]) for a, b in pairs if min(len(a), len(b)) >= horizon]
            windows[horizon] = summarize(complete)
        audits = dict(windows=windows, terminalPairs=len(pairs), reportOrder=["ordinary", "cheaper"],
                      script=base.hash_file(Path(__file__)), ledger=base.hash_file(OUT / "terminal.json"),
                      interpretation="Post-hoc. Include pairs only when both arms reached the full specified window. Empty and standby count only logged events. A nonempty approximate belief can still lack the true board.")
        base.save(OUT / "belief-windows.json", audits)
        print(windows)


if __name__ == "__main__":
    audit()
