"""Audit the restored games and compare gains in genuinely forcing and other positions."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.early_trap.attack_survey import label
from benchmarks.second_opinion.continuations import compare
from benchmarks.second_opinion.review_branches import review
from benchmarks.submission_composition.study import read, save

def audit(path):
    p = read(path)
    dest = ROOT / p["output"]
    review(dest)
    originals = read(ROOT / "results/local-private-forcing-attacks-2026-11-15-v1/offer-outcomes.json")
    lookup = {r["game"]["folder"]: r for r in originals}
    branches = read(dest / "rows.json")
    official = read(dest / "comparison.json")
    assert len(branches) == 224 and len(p["cases"]) == 28
    assert all(r["status"] == "complete" for r in branches)
    verified = compare(p, branches)
    assert official == verified
    assert len({r["originSeed"] for r in p["cases"].values()}) == 28
    assert Counter(r["side"] for r in p["cases"].values()) == {"black": 14, "white": 14}
    case_points = defaultdict(lambda: defaultdict(lambda: [0., 0.]))
    case_lengths = defaultdict(list)
    for r in branches:
        j = r["job"]
        c = p["cases"][str(j["parent"])]
        score = .5 if r["result"] == "1/2-1/2" else float((r["result"]=="1-0") == (c["side"]=="white"))
        case_points[c["index"]][j["opponent"]][j["action"]] += score
        case_lengths[c["index"], j["action"]].append(r["plies"])
    groups = defaultdict(lambda: defaultdict(lambda: [0., 0.]))
    cases = []
    for case in p["cases"].values():
        b, reps, _, _ = position(p, case)
        original = lookup[case["folder"]]
        assert case["actions"] == [original["offer"][a] for a in ("native", "choice")]
        labels = [label(b, act, reps) for act in case["actions"]]
        assert labels == original["truth"]
        group = "newForce" if labels[1] == "W" and labels[0] != "W" else "other"
        values = case_points[case["index"]]
        for opponent, pair in values.items():
            for arm, pts in enumerate(pair):
                groups[group][opponent][arm] += pts
                if labels[arm] == "W":
                    assert pts == 2., (case["id"], opponent, arm, pts)
        cases.append(dict(parent=case["index"], origin=case["originGame"], ply=case["ply"], side=case["side"],
                          actions=case["actions"], labels=labels, group=group, points=values,
                          alternativePlies=case_lengths[(case["index"], 1)]))
    report = dict(passed=official["thresholdPassed"], cases=cases,
        sourcePositions=dict(Counter(r["group"] for r in cases)), groupPoints=groups,
        results={k:{x:y for x,y in v.items() if x!="gainByFamily"} for k,v in official["opponents"].items()})
    save(dest/"attack-return-audit.json",report)
    print({k:v for k,v in report.items() if k!="cases"})


if __name__ == "__main__":
    with compute_slot("independent forcing-attack continuation audit"):
        audit(Path(sys.argv[1]))
