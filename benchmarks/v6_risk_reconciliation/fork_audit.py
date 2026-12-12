"""Regrade the selected endgame continuations from the referee frames and archived history."""

import gzip
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared


def read(path):
    with (gzip.open(path, "rt") if path.suffix == ".gz" else path.open()) as stream:
        return json.load(stream)


def audit(folder):
    plan = read(folder / "protocol.json")
    summary = read(folder / "result.json")
    with (folder / "closed.jsonl").open() as stream:
        closed = {row["job"]["seed"]: row for row in map(json.loads, stream)}
    assert len(closed) == len(plan["jobs"]) == 32
    origins = {}
    for i, case in enumerate(plan["cases"]):
        archive = Path(case["archive"])
        archive_frames = read(archive / "replay.json.gz")["frames"]
        own = int(case["seat"] == "black")
        win = ("1-0", "0-1")[own]
        ply = case["ply"]
        clocks = archive_frames[ply + 1]["clocks"]
        lengths = []
        scores = {"original": 0., "alternative": 0.}
        reasons = Counter()
        examples = []
        failed = []
        bank_losses = []
        for job in plan["jobs"]:
            if job["case"] != i:
                continue
            seed = job["seed"]
            receipt = closed[seed]
            assert receipt["job"] == job
            if not receipt["ok"]:
                failed.append(seed)
                continue
            dest = folder / str(seed)
            endpoint = read(dest / "endpoint.json")
            pair = read(dest / "pair.json")
            assert endpoint["case"] == case and endpoint["job"] == job
            assert pair["original"]["probes"] == pair["alternative"]["probes"]
            for a, b in zip(pair["original"]["snapshot"], pair["alternative"]["snapshot"], strict=True):
                assert a["workers"] == b["workers"] and a["seq"] == b["seq"]
            for label in scores:
                game = read(dest / (label + ".json.gz"))
                outcome = game["outcome"]
                assert outcome == pair[label]["outcome"] == receipt["outcomes"][label]
                assert pair[label]["startClocks"] == endpoint["clocks"]
                assert game["frames"][:ply + 1] == archive_frames[:ply + 1]
                assert game["frames"][ply + 1]["clocks"] == clocks
                assert game["frames"][ply + 1]["move"] == case[label]
                audit_frames(dict(frames=game["frames"], **outcome), 800)
                following = len(game["frames"]) - ply - 2
                assert following == pair[label]["plies"]
                points = .5 if outcome["result"] == "1/2-1/2" else float(outcome["result"] == win)
                scores[label] += points
                if label == "original":
                    assert game["frames"] == archive_frames and points == 0 and following == 0
                else:
                    lengths.append(following)
                    reasons[outcome["reason"]] += 1
                    if outcome.get("failedSide"):
                        bank_losses.append(dict(seed=seed, side=outcome["failedSide"], reason=outcome["reason"]))
                    if all(r["points"] != points for r in examples):
                        examples.append(dict(seed=seed, points=points, furtherPlies=following,
                            firstMoves=[f["move"] for f in game["frames"][ply + 1:ply + 9]]))
        assert len(lengths) + len(failed) == 8
        assert all(summary["scores"][case["id"]][k]["points"] == v for k, v in scores.items())
        origins[case["id"]] = dict(completedPairs=len(lengths), invalidSeeds=failed, points=scores,
            alternativeReasons=dict(reasons), receiptForfeits=bank_losses, examples=examples,
            medianAdditionalPlies=median(lengths) if lengths else None)
    assert sum(r["completedPairs"] for r in origins.values()) == summary["completed"]
    return dict(completePairs=summary["completed"], protocolSHA256=shared.sha(folder / "protocol.json"),
                originalPoints=sum(r["points"]["original"] for r in origins.values()),
                escapePoints=sum(r["points"]["alternative"] for r in origins.values()), origins=origins)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    report = audit(path)
    shared.save(path / "independent-audit.json", report)
    print(json.dumps(report, indent=2))
