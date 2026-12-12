"""Check whether agreement across resampled openings improves a one-move override."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from benchmarks.v7_target_points.analyze import outcomes
from benchmarks.v7_target_response.policy import features


ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "benchmarks/plans/local-v7-target-opening-stability-2026-11-27-v1.json"
ARMS = ("native", "alternative", "ridge", "agreement")


def study(plan):
    source = ROOT / plan["source"]
    for path, digest in plan["hashes"].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    origins = json.loads((source / "protocol.json").read_bytes())["origins"]
    groups = defaultdict(list)
    for spec in origins:
        if spec["split"] != "development":
            continue
        row = json.loads((source / "forks" / str(spec["index"]) / "receipt.json").read_bytes())
        assert all(row[k] == spec[k] for k in ("index", "turn", "side", "block", "split"))
        if row["enrolled"]:
            assert [rep["seed"] for rep in row["replicates"]] == spec["futureSeeds"]
            assert all(not outcome["failedSide"] for rep in row["replicates"] for outcome in rep["outcomes"].values())
        groups[row["block"]].append(row)
    blocks = sorted(groups)
    assert len(blocks) == 48 and all(sorted(r["side"] for r in groups[b]) == [0, 1] for b in blocks)

    rng = np.random.default_rng(plan["seed"])
    records = {arm: Counter() for arm in ARMS}
    decisions = []
    for block in blocks:
        other = [b for b in blocks if b != block]
        fitting = [row for b in other for row in groups[b] if row["enrolled"]]
        x = np.stack([features(row) for row in fitting])
        y = np.array([np.mean([a - n for n, a in outcomes(row)]) for row in fitting])
        rows_by_family = [np.array([i for i, row in enumerate(fitting) if row["block"] == b]) for b in other]
        penalty = plan["penalty"] * np.eye(x.shape[1])

        def coefficients(x_train, y_train):
            return np.linalg.solve(x_train.T @ x_train + penalty, x_train.T @ y_train)

        ridge = coefficients(x, y)
        ensemble = []
        for _ in range(plan["bootstrapFits"]):
            sampled = rng.integers(len(other), size=len(other))
            ix = np.concatenate([rows_by_family[j] for j in sampled]).astype(int)
            ensemble.append(coefficients(x[ix], y[ix]))
        for row in groups[block]:
            entry = dict(index=row["index"], block=block, side=row["side"], enrolled=row["enrolled"])
            gains = dict.fromkeys(ARMS, 0.)
            if row["enrolled"]:
                v = features(row)
                ordinary_switch = bool(ridge @ v > 0)
                support = float(np.mean(np.asarray(ensemble) @ v > 0))
                switches = dict(native=False, alternative=True, ridge=ordinary_switch,
                                agreement=ordinary_switch and support >= plan["minSupport"])
                pairs = outcomes(row)
                for arm, switch in switches.items():
                    for native, alternative in pairs:
                        records[arm][alternative if switch else native] += 1
                    if switch:
                        gains[arm] = float(np.mean([a - n for n, a in pairs]))
                entry.update(switches=switches, support=support)
            decisions.append(dict(**entry, gain=gains))

    def compare(a, b):
        deltas = np.array([np.mean([r["gain"][a] - r["gain"][b] for r in decisions if r["block"] == block])
                           for block in blocks])
        draws = np.random.default_rng(plan["intervalSeed"]).choice(deltas, size=(10000, len(blocks))).mean(axis=1)
        return dict(mean=float(deltas.mean()), interval=np.quantile(draws, [.025, .975]).tolist())

    def report(arm):
        count = records[arm]
        return dict(wins=count[1.], draws=count[.5], losses=count[0.], points=count[1.] + .5 * count[.5],
                    switches=sum(r.get("switches", {}).get(arm, False) for r in decisions),
                    versusNative=compare(arm, "native"))

    summary = {arm: report(arm) for arm in ARMS}
    difference = compare("agreement", "ridge")
    passes = difference["interval"][0] > 0 and summary["agreement"]["versusNative"]["mean"] > 0
    return dict(developmentFamilies=len(blocks), scheduled=len(decisions), enrolled=sum(r["enrolled"] for r in decisions),
                arms=summary, agreementMinusRidge=difference, qualifiesForFreshTest=passes, decisions=decisions)


if __name__ == "__main__":
    plan = json.loads(PLAN.read_bytes())
    result = study(plan)
    output = ROOT / plan["output"]
    output.mkdir(exist_ok=False)
    (output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "decisions"}, indent=2))
