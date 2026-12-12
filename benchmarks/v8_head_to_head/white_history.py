"""Isolate the effect of the frozen history table when Fogitos plays White."""
from pathlib import Path
from statistics import mean
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_head_to_head import study as base


def roster(plan):
    return [dict(spec, candidate="histories") for spec in base.infra.roster(plan, "match")
            if spec["color"] == "white"]


def score(plan, rows):
    specs = {r["id"]: r for r in roster(plan)}
    assert len(rows) == len({r["id"] for r in rows}) == len(specs) == 400
    by_arm = {"off": {}, "weighted": {}}
    for r in rows:
        assert all(r[k] == v for k, v in specs[r["id"]].items())
        assert r["arm"] != "off" or r["applied"] == 0
        by_arm[r["arm"]][r["seed"]] = r
    off, weighted = by_arm["off"], by_arm["weighted"]
    assert set(off) == set(weighted) and len(off) == 200
    differences = [weighted[s]["points"] - off[s]["points"] for s in sorted(off)]
    panels = {}
    for arm, games in by_arm.items():
        points = [r["points"] for r in games.values()]
        panels[arm] = dict(games=len(points), points=sum(points), wins=points.count(1),
                           losses=points.count(0), draws=points.count(.5),
                           applied=sum(r["applied"] for r in games.values()),
                           forfeits=[r["id"] for r in games.values() if r["forfeit"]])
    return dict(games=400, panels=panels, pairedGain=mean(differences),
                paired95=base.interval(differences, plan["bootstrapSeed"])["paired95"],
                improved=sum(x > 0 for x in differences), worsened=sum(x < 0 for x in differences),
                tied=differences.count(0))


def run(plan, path):
    with patch.object(base, "__file__", __file__), patch.object(base, "roster", roster), patch.object(base, "score", score):
        base.run(plan,path)


if __name__ == "__main__":
    path = Path(sys.argv[1]).resolve()
    plan = base.read(path)
    if len(sys.argv) == 2:
        with base.bank.compute_slot(plan["id"]):
            run(plan,path)
    elif sys.argv[2] == "--lane":
        with patch.object(base.infra.isolated_bank_study, "ObservedStops", base.infra.PatientStops):
            base.infra.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:
        base.play(plan, Path(sys.argv[2]))
