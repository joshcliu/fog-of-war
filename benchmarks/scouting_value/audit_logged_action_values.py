"""Compare archived, private root action values with later paired terminal points."""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.grade_paired_ray import read_returns
from benchmarks.scouting_value.paired_ray_trainer import PLAN, twin_inputs
from benchmarks.submission_composition.study import read, save, sha


def main():
    design = read(PLAN)
    twins = read(ROOT / design["twins"])
    table, _, outcome_pins = read_returns(design, twins)
    rows = []
    for family in range(len(table)):
        case, _, packet, source = twin_inputs(twins, family)
        values = packet["row"]["kingGuard"]["values"]
        reference, alternative = case["actions"]
        cells = table[family]
        if not np.isfinite(cells).all():
            continue
        advantage = (cells[..., 1] - cells[..., 0]).mean(axis=(1, 2))
        rows.append(dict(family=family, moves=case["actions"], values=[values[reference], values[alternative]],
                         deltaQ=values[alternative]-values[reference], advantage=advantage.tolist(),
                         searchPacket=sha(source)))
    q = np.array([r["deltaQ"] for r in rows])
    points = np.array([r["advantage"] for r in rows])
    assert len(rows) == 31 and len(outcome_pins) == 511
    actual = points.mean(axis=1)
    decision = np.sign(q)
    directional = decision * actual
    gain = np.maximum(decision, 0) * actual + (decision == 0) * actual / 2
    bootstrap = np.random.default_rng(20261118).integers(len(q), size=(10000, len(q)))
    interval = np.quantile(gain[bootstrap].mean(axis=1), [.025, .975])
    report = dict(method="Descriptive follow-up on all complete 2-move families; no fitted parameters. "
                  "Frozen first-search values; terminal gains equally weight worlds, defenders and repeats. "
                  "Families share no source seeds/openings. Tied Q choices split evenly.",
                  protocol=sha(ROOT / design["twins"]), script=sha(Path(__file__)),
                  completeFamilies=len(rows), excluded=[f for f in range(len(table)) if not np.isfinite(table[f]).all()],
                  terminalGames=len(rows)*16, terminalPointsAgree=int((directional>0).sum()),
                  terminalPointsDisagree=int((directional<0).sum()),
                  tiesSearch=int((q==0).sum()), tiesTerminalPoints=int((actual==0).sum()),
                  higherSearchValueGainVsArchivedReference=float(gain.mean()),
                  family95=interval.tolist(), perFamily=rows)
    dest = ROOT / "results/local-paired-ray-consequences-2026-11-18-v1/root-values-vs-terminal.json"
    if dest.exists():
        assert read(dest) == report
    else:
        save(dest, report)
    print({k:v for k,v in report.items() if k not in ("method","perFamily")})


if __name__ == "__main__":
    with compute_slot("Compare historical root values with matched terminal returns"):
        main()
