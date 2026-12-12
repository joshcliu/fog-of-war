"""Estimate how often paired rollout preferences transfer to a new seed or defender."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.population_advantage_fit import DEFENDERS, examples
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def bounds(pairs):
    grouped = defaultdict(list)
    for group, gain in pairs:
        grouped[group].append(gain)
    blocks = [grouped[k] for k in sorted(grouped)]
    sizes = np.array([len(b) for b in blocks])
    sums = np.array([sum(b) for b in blocks])
    rng = np.random.default_rng(147860049)
    draws = rng.integers(len(blocks), size=(10000, len(blocks)))
    boot = sums[draws].sum(1) / sizes[draws].sum(1)
    return dict(positions=len(pairs), families=len(blocks), gainPoints=float(sums.sum()),
                meanGain=float(sums.sum()/sizes.sum()), paired95=np.quantile(boot, [.025, .975]).tolist())


def teachers(cases):
    gains = defaultdict(lambda: defaultdict(list))
    switched = defaultdict(Counter)
    for c in cases:
        native, rewards = c["native"], c["returns"]
        for defender in DEFENDERS:
            other = next(s for s in DEFENDERS if s != defender)
            n = len(rewards[defender][native])
            assert n >= 2 and n % 2 == 0
            for label, sources in (("sameDefender", [defender]), ("otherDefender", [other]),
                                   ("bothDefenders", DEFENDERS)):
                deltas = []
                for train, test in ((slice(0, n//2), slice(n//2, n)), (slice(n//2, n), slice(0, n//2))):
                    values = {a: np.mean([rewards[s][a][train] for s in sources]) for a in c["menu"]}
                    pick = min(values, key=lambda a: (-values[a], a != native, a))
                    switched[defender][label] += int(pick != native)
                    y = rewards[defender]
                    deltas.append(np.mean(y[pick][test]) - np.mean(y[native][test]))
                gains[defender][label].append((c["group"], np.mean(deltas)))
    return {d: {k: dict(**bounds(x), switchesOfTwicePositions=switched[d][k]) for k, x in arms.items()}
            for d, arms in gains.items()}


def fresh_cases(plan):
    from benchmarks.branch_iteration.audit_planner_returns import verify
    root = ROOT / plan["output"]
    verify(ROOT / "benchmarks/plans" / (plan["id"] + ".json"))
    frozen = read(ROOT / plan["predictionFile"])
    tables = defaultdict(lambda: {s: defaultdict(dict) for s in DEFENDERS})
    for job in plan["jobs"]:
        c = plan["cases"][str(job["parent"])]
        r = read(root / f"branch-{job['index']:04d}" / "result.json")
        assert r["job"] == job and r["status"] == "complete"
        move = c["actions"][job["action"]]
        y = .5 if r["result"] == "1/2-1/2" else float((r["result"] == "1-0") == (c["side"] == "white"))
        bucket = tables[c["id"]][job["opponent"]][move]
        assert job["repeat"] not in bucket
        bucket[job["repeat"]] = y
    games = []
    comparisons = {s: defaultdict(list) for s in DEFENDERS}
    switches = 0
    for case in plan["cases"].values():
        name, group = case["id"], case["originSeed"]
        native, four = case["policy"]["native"], case["policy"]["diverse"]
        predicted = frozen[name]["moves"]["population"]
        assert predicted in (native, four)
        switches += int(predicted != native)
        rewards = {}
        for defender, moves in tables[name].items():
            assert all(set(x) == set(range(plan["repeats"])) for x in moves.values())
            rewards[defender] = {m: [r[i] for i in range(plan["repeats"])] for m, r in moves.items()}
            for label, reference in (("native", native), ("four", four)):
                comparisons[defender][label].append((group, np.mean(rewards[defender][predicted]) -
                                                     np.mean(rewards[defender][reference])))
        games.append(dict(native=native, group=group, menu=sorted({native, four}), returns=rewards))
    scores = {s: {k: bounds(v) for k, v in arms.items()} for s, arms in comparisons.items()}
    eligible = switches >= 4 and all(m["native"]["paired95"][0] > 0 and m["four"]["gainPoints"] >= 0
                                     for m in scores.values())
    return games, dict(registeredPopulationPolicy=scores, candidateSwitches=switches,
                       eligibleForUnseenOpponent=eligible)


def main(path, historical):
    plan = read(path)
    if historical:
        rows = examples(plan)
        cases = [dict(native=r["native"], menu=sorted(r["features"]), returns=r["returns"],
                      group=r["family"]) for r in rows]
        result = dict(source="historical, post hoc, within-origin rollout labels")
    else:
        cases, result = fresh_cases(plan)
    result.update(halfTransfer=teachers(cases), reviewSha256=sha(Path(__file__)), protocol=sha(path))
    target = ROOT / plan["output"] / ("historical-transfer.json" if historical else "population-review.json")
    if target.exists():
        assert read(target) == result
    else:
        save(target, result)
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("protocol", type=Path)
    parser.add_argument("--historical", action="store_true")
    args = parser.parse_args()
    with compute_slot("review paired rollouts on independent seeds and opposite defender"):
        main(args.protocol, args.historical)
