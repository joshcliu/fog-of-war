"""Score frozen choices on the complete crossed dataset, bounding every missing outcome."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_returns import audit
from benchmarks.submission_composition.study import read, save, sha

DESIGN = ROOT / "benchmarks/plans/private-followup-advantage-2026-11-16-v1.json"


def main():
    design = read(DESIGN)
    out = ROOT / design["output"]
    for file, checksum in read(out / "seal.json").items():
        assert sha(out / file) == checksum, file
    for file, checksum in read(out / "provenance.json").items():
        assert sha(ROOT / file) == checksum, file
    plan = read(ROOT / design["activeForks"])
    archive = ROOT / plan["output"]
    assert read(archive / "protocol.json") == plan
    pilots = read(archive / "pilots.json")
    assert len(pilots) == 4 and all(p["ok"] for p in pilots)
    pins = read(archive / "pins.json")
    for filename, checksum in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[filename] == checksum, filename
    local_pins = {name: value for name, value in pins.items() if (ROOT / name).is_file()}
    for filename, checksum in local_pins.items():
        assert sha(ROOT / filename) == checksum, filename
    remote = read(archive / "review.json")
    verified = audit(plan, archive)
    assert verified == {**remote, "familyOutcomes": {int(f): v for f, v in remote["familyOutcomes"].items()}}
    choices = read(out / "decisions.json")
    assert {row["id"] for row in choices} == {c["id"] for c in plan["cases"].values()}
    assert len(choices) == len(plan["cases"])
    gains = defaultdict(lambda: defaultdict(list))
    summaries = {}
    for opponent in plan["opponents"]:
        totals = defaultdict(float)
        for row in choices:
            case = plan["cases"][str(row["index"])]
            assert (row["id"], row["native"], row["testMenu"]) == (case["id"], case["native"], case["actions"])
            assert sha(ROOT / row["trace"]) == row["traceHash"]
            points = np.array(verified["familyOutcomes"][case["family"]][opponent]["points"])[:,case["variant"],:].sum(axis=0)
            rewards = dict(zip(case["actions"], map(float, points), strict=True))
            native = rewards[row["native"]]
            totals["native"] += native
            totals["outOf"] += 2
            for arm, move in row["restricted"].items():
                totals[arm] += rewards[move]
                gains[arm][case["family"]].append((rewards[move] - native) / 2)
                own = row["own"][arm]
                if own in rewards:
                    lo = hi = rewards[own]
                else:
                    lo, hi = 0.0, 2.0
                    totals[arm + "MissingDecisions"] += 1
                totals[arm + "FullDeltaLow"] += lo - native
                totals[arm + "FullDeltaHigh"] += hi - native
        assert totals["native"] == verified["points"][opponent]["observed"]
        summaries[opponent] = dict(totals)
    intervals = {}
    for arm, by_family in gains.items():
        assert len(by_family) == verified["familyCount"] and all(len(v) == 4 for v in by_family.values())
        means = np.array([np.mean(by_family[f]) for f in sorted(by_family)])
        rng = np.random.default_rng(plan["seedBase"] + 39)
        samples = means[rng.integers(len(means), size=(20000, len(means)))].mean(axis=1)
        intervals[arm] = {"pointRateDifference": float(means.mean()), "paired95": np.quantile(samples, [.025,.975]).tolist()}
    passed = intervals["shared"]["paired95"][0] > 0 and all(
        o["shared"] > o["native"] and o["sharedFullDeltaLow"] > 0 for o in summaries.values())
    result = dict(choices=sha(out / "decisions.json"), remoteAudit=sha(archive / "review.json"),
                  verifiedPlies=verified["auditedPlies"], completed=verified["games"],
                  localVerifiedPins=len(local_pins), allRunnerPins=len(pins),
                  cleanPlayerExits=verified["cleanExits"], points=summaries, familyDifferences=intervals,
                  eligibleForWholeGameTest=bool(passed))
    save(out / "prospective.json", result)
    print(result, flush=True)


if __name__ == "__main__":
    with compute_slot("audit prospective private follow-up points"):
        main()
