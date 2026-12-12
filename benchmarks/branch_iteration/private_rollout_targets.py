"""Compare a short private rollout target and terminal outcomes across disjoint repeats."""
from collections import Counter, defaultdict
from itertools import islice
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import numpy as np
from benchmarks.branch_iteration.population_advantage_fit import DEFENDERS, examples
from benchmarks.branch_iteration.population_return_review import bounds
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves, observation, outcome, position_key


def features(view, white, ply):
    if not white:
        view = view.swapcase()
    values = (1, 3, 3, 5, 9)
    def material(pieces):
        return sum(view.count(piece) * v for piece, v in zip(pieces, values, strict=True)) / 39.
    return np.array([1., material("PNBRQ"), material("pnbrq"), float("k" in view),
                     1. - view.count("?") / 64., min(ply, 160) / 160., float(white)])


def score(result, white):
    assert result in ("1-0", "0-1", "1/2-1/2")
    return .5 if result == "1/2-1/2" else float((result == "1-0") == white)


def value_fit(plan, excluded_seeds, excluded_prefixes):
    xx = np.zeros((7, 7))
    xy = np.zeros(7)
    games, turns = 0, 0
    for row in read(ROOT / plan["ordinaryCorpus"])["games"]:
        if row["split"] != "train" or row["seed"] in excluded_seeds:
            continue
        file = ROOT / row["path"]
        assert sha(file) == row["sha256"]
        game = read(file)
        frames = game["frames"]
        prefix = tuple(f["move"] for f in frames[1:13])
        if any(prefix[:length] in prefixes for length, prefixes in excluded_prefixes.items()):
            continue
        x, y = [], []
        for t in range(8, len(frames) - 1):
            white = t % 2 == 0
            x.append(features(frames[t]["white" if white else "black"], white, t))
            y.append(score(game["result"], white))
        x = np.stack(x)
        xx += (x.T @ x) / len(x)
        xy += (x.T @ np.asarray(y)) / len(x)
        turns += len(x)
        games += 1
    assert games >= 100
    penalty = np.diag([0., *([.001] * 6)])
    return np.linalg.solve(xx / games + penalty, xy / games), games, turns


def private_views(path):
    with path.open() as file:
        for line in file:
            row = json.loads(line)
            if row["direction"] == "input" and row["value"].get("op") == "observe":
                yield row["value"]["observation"]


def future_value(root, case, board, repetitions, job, coeff, horizon):
    path = root / f"branch-{job['index']:04d}"
    result = read(path / "result.json")
    assert result["status"] == "complete" and result["job"] == job
    board = board.copy(stack=False)
    reps = repetitions.copy()
    white = case["side"] == "white"
    actor = private_views(path / case["side"] / "private-rpc.jsonl")
    try:
        with (path / "moves.jsonl").open() as file:
            depth = min(result["plies"], horizon)
            last_view = None
            for i in range(depth):
                move = json.loads(next(file))["move"]
                if i == 0:
                    assert move == case["actions"][job["action"]]
                assert outcome(board, reps) is None and move in {m.uci() for m in fow_moves(board)}
                board.push_uci(move)
                reps[position_key(board)] += 1
                if i + 1 < result["plies"]:
                    last_view = next(actor)
                    assert last_view == observation(board, white)
        if depth == result["plies"]:
            assert outcome(board, reps) == (result["result"], result["reason"])
            return score(result["result"], white), True
        assert last_view is not None and board.turn == white and outcome(board, reps) is None
        return float(np.clip(features(last_view, white, case["ply"] + depth) @ coeff, 0, 1)), False
    finally:
        actor.close()


def measure(cases):
    gains = {s: defaultdict(list) for s in DEFENDERS}
    changes = {s: Counter() for s in DEFENDERS}
    for case in cases:
        native, ends, forecasts = case["native"], case["returns"], case["forecasts"]
        n = len(ends[DEFENDERS[0]][native])
        assert n >= 2 and n % 2 == 0
        for defender in DEFENDERS:
            totals = Counter()
            for train, test in ((slice(0, n//2), slice(n//2, n)), (slice(n//2, n), slice(0, n//2))):
                for label, target in (("short", forecasts), ("terminal", ends)):
                    preferences = {a: float(np.mean([target[s][a][train] for s in DEFENDERS])) for a in ends[defender]}
                    pick = min(preferences, key=lambda a: (-preferences[a], a != native, a))
                    changes[defender][label] += int(pick != native)
                    totals[label] += .5 * float(np.mean(ends[defender][pick][test]) - np.mean(ends[defender][native][test]))
            totals["shortMinusTerminal"] = totals["short"] - totals["terminal"]
            for label, gain in totals.items():
                gains[defender][label].append((case["family"], gain))
    return {s: {label: bounds(entries) for label, entries in arms.items()} for s, arms in gains.items()}, changes


def run(plan):
    output = ROOT / plan["output"]
    output.mkdir(exist_ok=False)
    save(output / "protocol.json", plan)
    for f, h in plan["hashes"].items():
        assert sha(ROOT / f) == h, f
    fit_design = read(ROOT / plan["preferenceDesign"])
    rows = examples(fit_design)
    reserved = read(ROOT / plan["freshPlan"])
    seeds = set(fit_design["reservedSeeds"]) | {r["seed"] for r in rows}
    excluded = defaultdict(set)
    protocols = {}
    case_lookup = {}
    for study in sorted({r["study"] for r in rows}):
        p = read(ROOT / "results" / study / "protocol.json")
        protocols[study] = p
        case_lookup[study] = {c["id"]: c for c in p["cases"].values()}
    for p, c in [(reserved, c) for c in reserved["cases"].values()] + [
        (protocols[r["study"]], case_lookup[r["study"]][r["id"]]) for r in rows]:
        prefix = tuple(f["move"] for f in read(ROOT / p["discovery"] / c["id"] / "prefix.json")[:12])
        excluded[len(prefix)].add(prefix)
    coef, training_games, training_turns = value_fit(plan, seeds, excluded)
    save(output / "forecaster.json", dict(coefficients=coef.tolist(), games=training_games, turns=training_turns))
    terminal_rows = total = 0
    for row in rows:
        p = protocols[row["study"]]
        case = case_lookup[row["study"]][row["id"]]
        b, reps, _, _ = position(p, case)
        forecasts = {s: defaultdict(dict) for s in DEFENDERS}
        for j in p["jobs"]:
            if j["parent"] != case["index"]:
                continue
            v, done = future_value(ROOT / "results" / row["study"], case, b, reps, j, coef, plan["horizon"])
            forecasts[j["opponent"]][case["actions"][j["action"]]][j["repeat"]] = v
            terminal_rows += int(done)
            total += 1
        row["forecasts"] = {s: {a: [v[i] for i in range(len(v))] for a, v in arm.items()}
                            for s, arm in forecasts.items()}
    card, changes = measure(rows)
    result = dict(positions=len(rows), branches=total, terminalWithinHorizon=terminal_rows,
                  trainingGames=training_games, trainingPlies=training_turns,
                  heldoutRepeatGains=card, choicesChanged=changes,
                  qualifies=all(arm["short"]["paired95"][0] > 0 and arm["shortMinusTerminal"]["meanGain"] > 0
                                for arm in card.values()))
    save(output / "target-values.json", [{k:r[k] for k in ("study","id","native","family","forecasts")} for r in rows])
    save(output / "review.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("plan", type=Path)
    args = ap.parse_args()
    with compute_slot("audit short private rollout returns on independent branches"):
        run(read(args.plan))
