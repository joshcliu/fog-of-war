"""Independently replay the fetched native continuations and match each learner prefix."""
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.correction_followthrough import compare
from benchmarks.plan_returns.student_correction_review import replay
from benchmarks.submission_composition.study import read, save, sha

ROOT = Path(__file__).resolve().parents[2]
NAME = "sketch5-teacher-followthrough-2026-11-16-v1"


def audit():
    path = ROOT / "benchmarks/plans" / (NAME + ".json")
    plan = read(path)
    folder = ROOT / plan["output"]
    previous = ROOT / plan["predecessor"]
    assert read(folder / "protocol.json") == plan
    pins = read(folder / "pins.json")
    for key, expected in {**plan["hashes"], **plan["remoteHashes"]}.items():
        assert pins[key] == expected
    locally_available = {k: v for k, v in pins.items() if (ROOT / k).is_file()}
    for key, value in locally_available.items():
        assert sha(ROOT / key) == value, key
    progress = [json.loads(line) for line in (folder / "progress.jsonl").read_text().splitlines()]
    assert sorted(r["index"] for r in progress if r["ok"]) == list(range(len(plan["jobs"])))
    assert len(progress) == len(plan["jobs"])
    computed = compare(plan, folder, previous)
    assert computed == read(folder / "review.json")
    panels = defaultdict(list)
    rows = []
    for job in plan["jobs"]:
        row = replay(plan, folder, job)
        prior = read(previous / f"branch-{job['index']:04d}" / "result.json")
        histories = row.pop("receipt")
        assert all(v["history"] == prior["receipt"][side]["history"] for side, v in histories.items())
        rows.append(row)
        panels[row["defender"] + ("-teacher" if row["action"] else "-student")].append(row)
    summary = {}
    for name, group in panels.items():
        losses = [r["losingMove"] for r in group if r["losingMove"]]
        summary[name] = dict(games=len(group), points=sum(r["points"] for r in group),
                             results=dict(Counter(r["points"] for r in group)),
                             medianSuffixPlies=statistics.median(r["plies"] for r in group),
                             capturableLosses=len(losses), allAttackersHidden=sum(r["allAttackersHidden"] for r in losses),
                             escapeAvailable=sum(r["alternatives"] > 0 for r in losses))
    destination = ROOT / "results/local-native-followthrough-review-2026-11-16-v1"
    destination.mkdir(exist_ok=False)
    save(destination / "branches.json", rows)
    save(destination / "review.json", dict(panels=summary, branches=len(rows), matchedPrivatePrefixes=2*len(rows),
         totalPlies=sum(r["plies"] for r in rows), verifiedLocalPins=len(locally_available), registeredPins=len(pins),
         cleanProcessExits=2*len(rows), remoteScore=sha(folder/"review.json"), protocol=sha(path),
         source=sha(Path(__file__)), branchResults=sha(destination/"branches.json")))
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("native followthrough independent audit"):
        audit()
