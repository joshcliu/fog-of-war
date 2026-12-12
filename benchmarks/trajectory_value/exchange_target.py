"""Test whether short-horizon exchange labels predict action quality on another repeat."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.leaf_learning.closed_review import FowBoard, compute_slot, material
from benchmarks.trajectory_value.data import catalog, digest, read

PROTOCOL = Path(__file__).with_name("exchange_target_protocol.json")
HORIZONS = (4, 8, 16)


def branch_labels(record, initial, job, hasher):
    folder = record["folder"] / f"branch-{job['index']:04d}"
    result = read(folder / "result.json")
    events = [json.loads(line) for line in (folder / "moves.jsonl").read_text().splitlines()]
    case = record["case"]
    assert result["job"] == job and result["status"] == "complete"
    assert len(events) == result["plies"] and events[0]["source"] == "forced"
    assert events[0]["move"] == case["actions"][job["action"]]
    for path in (folder / "result.json", folder / "moves.jsonl"):
        hasher.update(str(path.relative_to(ROOT)).encode())
        hasher.update(digest(path).encode())
    own = case["side"] == "white"
    points = {"1-0": float(own), "0-1": float(not own), "1/2-1/2": 0.5}[result["result"]]
    initial_material = material(initial, own)
    board = initial.copy(stack=False)
    values = {}
    for ply, event in enumerate(events[:max(HORIZONS)], start=1):
        board.push_uci(event["move"])
        if ply in HORIZONS and ply < len(events):
            values[ply] = material(board, own) - initial_material
    for horizon in HORIZONS:
        if horizon >= len(events):
            values[horizon] = 100 * (2 * points - 1)
    assert set(values) == set(HORIZONS)
    return dict(values=values, plies=len(events), points=points)


def choice_gain(select, evaluate, label):
    if label == "terminal":
        signals = [branch["points"] for branch in select]
    else:
        signals = [branch["values"][label] for branch in select]
    scores = np.array([branch["points"] for branch in evaluate])
    winners = np.array(signals) == max(signals)
    return float(scores[winners].mean() - scores.mean())


def evaluate_cases(protocol):
    rows = []
    source = hashlib.sha256()
    jobs = 0
    for record in catalog(read(ROOT / protocol["sourceProtocol"])):
        case = record["case"]
        board = FowBoard()
        for move in record["prefix"]:
            board.push_uci(move)
        assert board.turn == (case["side"] == "white")
        cells = defaultdict(dict)
        for job in record["jobs"]:
            cell = cells[job["opponent"], job["repeat"]]
            assert job["action"] not in cell
            cell[job["action"]] = branch_labels(record, board, job, source)
            jobs += 1
        for defender in sorted({opponent for opponent, _ in cells}):
            repeats = sorted(rep for op, rep in cells if op == defender)
            assert len(repeats) % 2 == 0
            for first, second in zip(repeats[::2], repeats[1::2]):
                menus = []
                for rep in (first, second):
                    cell = cells[defender, rep]
                    assert set(cell) == set(range(len(case["actions"])))
                    menus.append([cell[i] for i in range(len(cell))])
                live = all(branch["plies"] > 8 for menu in menus for branch in menu)
                gains = {}
                for label in (*HORIZONS, "terminal"):
                    gains[str(label)] = sum(choice_gain(menus[i], menus[1-i], label) for i in range(2)) / 2
                rows.append(dict(case=record["name"] + "/" + case["id"], defender=defender,
                                 group=record["group"], split=record["split"], live=live, gains=gains))
    return rows, jobs, source.hexdigest()


def summarize(rows, key, protocol):
    if not rows:
        return dict(comparisons=0, cases=0, groups=0, gain=None, interval=None)
    case_values = defaultdict(list)
    for row in rows:
        case_values[row["group"], row["case"]].append(row["gains"][key])
    by_group = defaultdict(list)
    for (group, _), values in case_values.items():
        by_group[group].append(np.mean(values))
    rates = np.array([np.mean(values) for _, values in sorted(by_group.items())])
    rng = np.random.default_rng(protocol["bootstrapSeed"])
    means = rates[rng.integers(len(rates), size=(protocol["bootstrapDraws"], len(rates)))].mean(axis=1)
    return dict(comparisons=len(rows), cases=len(case_values), groups=len(rates),
                gain=float(rates.mean()), interval=np.quantile(means, [0.025, 0.975]).tolist())


def run():
    protocol = read(PROTOCOL)
    rows, jobs, source = evaluate_cases(protocol)
    report = {}
    for split in ("train", "test"):
        cohort = [row for row in rows if row["split"] == split]
        report[split] = {key: summarize(cohort, key, protocol) for key in ("4", "8", "16", "terminal")}
        report[split]["live8"] = summarize([row for row in cohort if row["live"]], "8", protocol)
        report[split]["byDefender8"] = {
            name: summarize([row for row in cohort if row["defender"] == name], "8", protocol)
            for name in sorted({row["defender"] for row in cohort})
        }
    test = report["test"]
    eligible = (test["8"]["groups"] >= 12 and test["8"]["interval"][0] > 0 and
                test["live8"]["gain"] is not None and test["live8"]["gain"] > 0 and
                all(item["gain"] > 0 for item in test["byDefender8"].values()))
    result = dict(branches=jobs, orderedInputDigest=source, protocolHash=digest(PROTOCOL),
                  implementationHash=digest(Path(__file__)), gainOverUniform=report, eligible=eligible)
    output = ROOT / protocol["output"]
    output.mkdir(parents=True, exist_ok=True)
    for filename, payload in (("review.json", result), ("origins.json", rows), ("protocol.json", protocol)):
        path = output / filename
        if path.exists():
            assert read(path) == payload
        else:
            path.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(dict(branches=jobs, test=test, eligible=eligible)))


if __name__ == "__main__":
    with compute_slot("cross-repeat short-horizon exchange label study"):
        run()
