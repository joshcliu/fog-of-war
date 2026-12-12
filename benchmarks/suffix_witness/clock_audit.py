"""Audit the one-off debit against the clocks of the actual recorded continuation."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main(folder):
    protocol = read(folder / "protocol.json")
    review = read(folder / "agreement-review.json")
    rows = []
    for spec, checked in zip(protocol["cases"], review["cases"], strict=True):
        assert spec["id"] == checked["case"]
        run = read(folder / spec["id"] / "result.json")
        seal = read(folder / spec["id"] / "sealed.json")
        private = read(ROOT / spec["private"])
        source = spec["sourceReplay"]
        assert sha(ROOT / source) == protocol["remoteHashes"][source]
        replay = read(ROOT / source)
        frames = replay["frames"]
        ply = len(private["observations"]) - 1
        side = int(private["side"]=="black")
        assert side == ply%2
        increment = replay["timeControl"]["incrementSeconds"]
        # Referee credits the increment after recording a successful move. Subtract it
        # to get the smallest pre-credit bank across the remaining real decisions.
        minimum = min(f["clocks"][side] - increment for f in frames[ply+1::2])
        early = run["early"]["charged"]
        full = run["full"]["charged"]
        layers = seal["layers"]
        first = layers[0]["seconds"] if layers else None
        rows.append(dict(case=spec["id"], cohort=spec["cohort"], mode=private["mode"],
                         firstScoredSeconds=first, earlyCharge=early, fullCharge=full,
                         minimumHistoricalClock=minimum, earlyShadowRemaining=minimum-early,
                         fullShadowRemaining=minimum-full))
    n = sum(protocol["originGames"].values())
    def totals(records):
        return dict(cases=len(records),
                    scoredBy={str(t):sum(r["firstScoredSeconds"] is not None and r["firstScoredSeconds"]<=t for r in records) for t in (2,5,15,30)},
                    everScored=sum(r["firstScoredSeconds"] is not None for r in records),
                    earlyShadowFlags=sum(r["earlyShadowRemaining"]<=0 for r in records),
                    fullShadowFlags=sum(r["fullShadowRemaining"]<=0 for r in records))
    report = dict(originatingGames=n, cases=rows, overall=totals(rows),
                  byInitialQueue={k:totals([r for r in rows if r["mode"]==k]) for k in ("finished","unfinished")},
                  perSourceGame={arm:sum(r[arm+"Charge"] for r in rows)/n for arm in ("early","full")},
                  minimumEarlySlack=min(r["earlyShadowRemaining"] for r in rows),
                  assumption="The entire once-per-game recovery charge is additional. Subsequent moves and times stay exactly as recorded. These are arithmetic clock checks, not alternative outcomes.")
    save(folder / "clock-audit.json",report)
    print({k:v for k,v in report.items() if k!="cases"})


if __name__=="__main__":
    with compute_slot("check one-time debits against the remaining recorded game clocks"):
        main(Path(sys.argv[1]))
