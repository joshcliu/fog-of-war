"""Apply the registered two-core activation rule to other completed Linux panels."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.admission import trace


PANELS = {
    "phase-clock": ("sketch5-v6-phase-clock-50-2026-11-21-v1", "fixtures.json", 200),
    "parallel-belief": ("sketch5-v6-belief-parallel-playing-2026-11-21-v1", "match-fixtures.json", 100),
}
FROZEN = "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain"
STANDBY = {"deadline", "empty", "searchDeadline"}


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(folder, spec):
    side = "black" if spec["color"] == "white" else "white"
    index = int(side == "black")
    cmd = read(folder / "receipt.json")["commands"][index]
    assert cmd[cmd.index("--brain") + 1].endswith("/" + FROZEN)
    game = json.loads(gzip.decompress((folder / "replay.json.gz").read_bytes()))
    own = trace(folder, side)
    other = trace(folder, spec["color"])
    completed = (len(game["frames"]) - index) // 2
    assert set(range(1, completed + 1)) - own.keys() <= {completed}
    assert own.keys() <= set(range(1, completed + 1))
    points = {"1-0": 1 - index, "0-1": index, "1/2-1/2": 0.5}[game["result"]]
    assert points == 1 - read(folder / "score.json")["points"]
    enter = None
    for turn in range(2, completed + 1):
        prev = own.get(turn - 1, {})
        opp = other.get(turn - 1 + index, {})
        bank = game["frames"][2 * (turn - 1) + index]["clocks"][index]
        if (bank <= 30 and prev.get("decisionSource") == "search" and
                prev.get("positions", 0) >= 262144 and prev.get("backlog") == 0 and
                opp.get("backlog") == 0):
            enter = turn
            break
    standby = [(turn, row["decisionSource"]) for turn, row in sorted(own.items())
               if row["decisionSource"] in STANDBY]
    return dict(id=spec["id"], family=spec["seed"], side=side, points=points, entry=enter,
                missingFinal=completed > 0 and completed not in own, standby=standby)


def summarize(rows):
    entered = [r for r in rows if r["entry"] is not None]
    result = dict(games=len(rows), families=len({r["family"] for r in rows}),
                  enrolled=len(entered), enrolledFamilies=len({r["family"] for r in entered}),
                  enrolledByColor=dict(Counter(r["side"] for r in entered)),
                  enrolledWDL=[sum(r["points"] == pts for r in entered) for pts in (1, 0.5, 0)],
                  missingFinal=sum(r["missingFinal"] for r in rows))
    for label, sources in (("deadline", {"deadline"}), ("anyStandby", STANDBY)):
        reached = [r for r in rows if any(s in sources for _, s in r["standby"])]
        eligible = [r for r in reached if r["entry"] is not None and
                    any(s in sources and t >= r["entry"] for t, s in r["standby"])]
        caught = sum(r["entry"] <= min(t for t, s in r["standby"] if s in sources)
                     for r in eligible)
        result[label] = dict(games=len(reached), byFirst=caught, everEligible=len(eligible),
                             families=len({r["family"] for r in eligible}),
                             additionalPointsIfEveryEligibleSeatWon=sum(1-r["points"] for r in eligible))
    result["standbyDecisions"] = dict(Counter(s for r in rows for _, s in r["standby"]))
    return result


def main():
    dest = ROOT / "results/local-v6-two-core-enrollment-transfer-2026-11-21-v1.json"
    if dest.exists():
        raise FileExistsError(dest)
    panels = {}
    for label, (name, roster, count) in PANELS.items():
        base = ROOT / "results" / name
        specs = read(base / roster)
        assert len({s["id"] for s in specs}) == len(specs) == count
        rows = [review(base / "match" / spec["id"], spec) for spec in specs]
        panels[label] = dict(summary=summarize(rows), cases=rows, rosterSHA256=sha(base / roster))
    output = dict(panels=panels, protocol=sha(Path(__file__).with_name("enrollment_review.md")),
                  source=sha(Path(__file__)), frozen=sha(ROOT / FROZEN), strengthGames=0)
    with dest.open("x") as handle:
        json.dump(output, handle, indent=2)
        handle.write("\n")
    print(json.dumps({k: p["summary"] for k, p in panels.items()}, indent=2))


if __name__ == "__main__":
    with compute_slot("Apply fixed two-core enrollment to archived v6 seats"):
        main()
