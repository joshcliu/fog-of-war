"""Audit the 512 private continuations and score the sealed action rankings."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.hidden_twin_returns import audit
from benchmarks.contextual_search.fork_origins import packets
from benchmarks.full_belief.twin_ranker import DESIGN
from benchmarks.submission_composition.study import read, save, sha


def score(family_returns, choices, opponents):
    scores = {key: [] for key in ("fitted", "native", "search", "reply")}
    for choice in choices:
        rows = family_returns[str(choice["family"])]
        for method, results in scores.items():
            # Within an origin each action has four returns against each opponent.
            results.append([np.asarray(rows[op]["outcomes"])[:, :, choice[method]].mean() for op in opponents])
    samples = {key: np.asarray(values) for key, values in scores.items()}
    count = len(choices)
    indices = np.random.default_rng(873211829).integers(count, size=(20000, count))
    comparison = {}
    for method in ("native", "search", "reply"):
        diff = samples["fitted"] - samples[method]
        paired = diff.mean(axis=1)
        comparison[method] = dict(byOpponent=dict(zip(opponents, diff.mean(axis=0).tolist())),
                                  delta=float(paired.mean()),
                                  paired95=np.quantile(paired[indices].mean(axis=1), [.025, .975]).tolist())
    passed = all(comparison[k]["paired95"][0] > 0 and min(comparison[k]["byOpponent"].values()) >= 0
                 for k in ("native", "search"))
    return dict(points={k: dict(zip(opponents, (v.sum(axis=0)*4).tolist())) for k, v in samples.items()},
                outOfPerOpponent=4*count, comparison=comparison, passedReturnGate=passed)


def main():
    design = read(DESIGN)
    held = ROOT / design["output"]
    seal = read(held / "seal.json")
    assert sha(held / "sealed-choices.json") == seal["choices"] and sha(held / "model.json") == seal["model"]
    choices = read(held / "sealed-choices.json")
    plan = read(ROOT / "benchmarks/plans" / (design["study"] + ".json"))
    root = ROOT / plan["output"]
    assert read(root / "protocol.json") == plan
    pins = read(root / "pins.json")
    assert all(pins[k] == v for k, v in {**plan["hashes"], **plan["remoteHashes"]}.items())
    for path, expected in pins.items():
        if (ROOT / path).is_file():
            assert sha(ROOT / path) == expected, path
    for path, expected in read(held / "training-pins.json").items():
        assert sha(ROOT / path) == expected, path
    computed = audit(plan, root)
    archived = read(root / "review.json")
    assert json.loads(json.dumps(computed)) == archived
    assert len(choices) == archived["families"] and archived["completed"] == 16 * len(choices)
    for row in choices:
        assert row["actions"] == plan["cases"][str(2 * row["family"])]["actions"]
    metrics = score(archived["byFamily"], choices, plan["opponents"])
    sources, errors = Counter(), []
    for job in plan["jobs"]:
        branch = root / f"branch-{job['index']:04d}"
        for side in ("white", "black"):
            for direction, packet in packets(branch / side):
                if direction == "output" and "row" in packet:
                    row = packet["row"]
                    sources[row["source"]] += 1
                    if row.get("error"):
                        errors.append(dict(branch=job["index"], side=side, ply=packet["ply"], error=row["error"]))
    result = dict(**metrics, completed=archived["completed"], families=len(choices), verifiedPlies=archived["plies"],
                  verifiedExits=archived["cleanPlayerExits"], decisions=sources, errors=errors,
                  eligibleForPlayingPrototype=metrics["passedReturnGate"] and not errors,
                  predictions=seal["choices"], protocol=sha(root / "protocol.json"), grader=sha(Path(__file__)))
    save(held / "terminal-audit.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("independent private replay and paired terminal action advantage audit"):
        main()
