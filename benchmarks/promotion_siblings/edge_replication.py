"""Apply the locked promotion prior to an independent frozen-release cohort."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.promotion_siblings.edge_study import inspect
from benchmarks.submission_composition.study import read, save, sha

STUDY = "sketch5-promotion-edge-origins-2026-11-14-rc1"


def summarize(games):
    pairs = defaultdict(lambda: defaultdict(list))
    gains = defaultdict(list)
    cases = []
    active_pairs = set()
    for game in games:
        group, seed = game["op"], game["seed"]
        rows = game["cases"]
        gain = float(np.mean([row["gain"] for row in rows])) if rows else 0.0
        pairs[group][seed].append((gain, bool(rows)))
        if rows:
            cases.extend(rows)
            active_pairs.add((group, seed))
            gains[group].append(gain)
    rng = np.random.default_rng(114850001)
    totals = np.zeros((5000, 2))
    for group in pairs.values():
        assert all(len(pair) == 2 for pair in group.values())
        samples = np.array([np.sum(pair, axis=0) for pair in group.values()])
        totals += samples[rng.integers(len(samples), size=(5000, len(samples)))].sum(axis=1)
    valid = totals[:, 1] > 0
    interval = np.quantile(totals[valid, 0] / totals[valid, 1], [.025, .975]).tolist() if valid.any() else None
    means = {op: float(np.mean(gains[op])) if gains[op] else None for op in pairs}
    all_gains = [s for values in gains.values() for s in values]
    risk = max((s["maxRiskChange"] for s in cases), default=0.0)
    return dict(games=len(games), families=len(active_pairs), activeGames=len(all_gains), squares=len(cases),
                labels=dict(Counter(s["label"] for s in cases)), truePromotionCases=sum(s["actuallyPromoted"] for s in cases),
                truthCoveredCases=sum(s["truthCovered"] for s in cases), gain=float(np.mean(all_gains)) if all_gains else None,
                pairedInterval=interval, groupMeans=means, maxActionRiskChange=risk,
                passed=bool(len(active_pairs) >= 8 and interval and interval[0] > 0 and
                            all(v is not None and v >= 0 for v in means.values()) and risk >= .01))


def check_original():
    original = read(ROOT / "results/promotion-edge-rc1.json")
    reconstructed = summarize(original["records"])
    for field in reconstructed:
        assert reconstructed[field] == original[field], field


def main():
    check_original()
    base = ROOT / "results" / STUDY
    plan = read(base / "protocol.json")
    assert plan == read(ROOT / "benchmarks/plans" / (STUDY + ".json"))
    assert read(base / "gate.json")["completed"]
    assert read(base / "inputs-before.json") == read(base / "inputs-after.json")
    jobs = [(base, g) for g in plan["games"] if g["stage"] == "population"]
    assert len(jobs) == 48 and {g["opponent"] for _, g in jobs} == {"auxiliary", "misty-resolve"}
    with ProcessPoolExecutor(8) as pool:
        games = list(pool.map(inspect, jobs))
    result = summarize(games)
    print(json.dumps(result, indent=2))
    save(ROOT / "results/promotion-edge-replication-rc1.json",
         dict(result, records=games, protocolSha256=sha(base / "protocol.json")))


if __name__ == "__main__":
    with compute_slot("promotion prior replication replay audit"):
        main()
