"""Replay two prespecified private cohorts and audit the cost of estimating move differences."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
import numpy as np
from uniform_random import ObservationTracker
from benchmarks.branch_iteration.native_planner_agreement import paired_interval
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from benchmarks.submission_composition.study import read, save, sha
from reference.evaluator import Stockfish
from research.multifidelity_world_search import cheap_value, deep_value, estimates
from research.observation_planner import Simulator, compatible_boards

PROTOCOL = ROOT / "benchmarks/plans/local-multifidelity-world-search-2026-11-16-v1.json"
ARM_NAMES = ("plain", "corrected", "cheap", "reference")
SEED = 193160001


def private_worlds(private_path, trace_path, case):
    data = read(private_path)
    white = case["side"] == "white"
    tracker = ObservationTracker(white)
    for ply, view in enumerate(data["observations"]):
        tracker.observe(view)
        if str(ply) in data["ownMoves"]:
            assert (ply % 2 == 0) == white
            tracker.record_move(chess.Move.from_uci(data["ownMoves"][str(ply)]))
    assert ply == case["ply"]
    menu = tuple(sorted(move.uci() for move in tracker.legal_moves()))
    with trace_path.open() as stream:
        entry, = [e for line in stream if (e := json.loads(line))["ply"] == ply]
    assert entry["source"] == "search" and not entry.get("error") and entry["move"] == case["policy"]["native"]
    assert set(case["actions"]).issubset(menu)
    worlds, excluded = compatible_boards(entry["roots"], tracker.current, white, menu)
    assert len(worlds) >= 8
    return worlds, excluded


def measure(job):
    case, private_path, trace_path, model, engine_path, seed = job
    worlds, excluded = private_worlds(private_path, trace_path, case)
    native = case["policy"]["native"]
    actions = [native, *sorted(set(case["actions"]) - {native})]
    rng = np.random.default_rng(seed)
    quantiles = rng.random(len(worlds))
    draws = [rng.choice(len(worlds), size=4, replace=False) for _ in range(128)]
    start = perf_counter()
    cheap = np.array([[cheap_value(board, action) for action in actions] for board in worlds])
    cheap_time = perf_counter() - start
    engine = Stockfish(engine_path)
    try:
        analyse = engine.engine.analyse
        def independent(board, *args, **kwargs):
            return analyse(board, *args, game=object(), **kwargs)
        engine.engine.analyse = independent
        sim = Simulator(RolloutOpponent(model), engine, case["ply"])
        start = perf_counter()
        deep = np.array([[deep_value(sim, board, action, q) for action in actions]
                         for board, q in zip(worlds, quantiles, strict=True)])
        deep_time = perf_counter() - start
    finally:
        engine.close()
    assert np.isfinite(deep).all() and np.isfinite(cheap).all()
    target = deep.mean(axis=0)
    broad = cheap.mean(axis=0)
    assert np.allclose(estimates(broad, cheap, deep), target, atol=1e-12, rtol=0)
    left, right = np.triu_indices(len(target), 1)
    best = target.max()
    metrics = defaultdict(list)
    first = {}
    for draw_number, indices in enumerate(draws):
        plain = deep[indices].mean(axis=0)
        corrected = estimates(broad, cheap[indices], deep[indices])
        for arm, values in zip(ARM_NAMES, (plain, corrected, broad, target), strict=True):
            winner = int(np.argmax(values))
            if draw_number == 0:
                first[arm] = actions[winner]
            error = values - target
            gap_mse = float(np.square(error[left] - error[right]).mean()) if len(left) else 0.
            metrics[arm].append([gap_mse, best - target[winner]])
    return dict(id=case["id"], index=case["index"], family=case["originSeed"],
                native=native, actions=actions, first=first, worlds=len(worlds), excluded=excluded,
                privateHash=sha(private_path), traceHash=sha(trace_path), seed=seed,
                metrics={k:np.mean(v, axis=0).tolist() for k,v in metrics.items()},
                cheapSeconds=cheap_time, enumeratedDeepSeconds=deep_time, stockfishCalls=engine.calls,
                cheapValues=cheap.tolist(), deepValues=deep.tolist())


def archived_points(rows, plan):
    root = ROOT / plan["output"]
    assert read(root / "wire-review.json")["cleanExits"] == 2 * len(plan["jobs"])
    returns = defaultdict(dict)
    for job in plan["jobs"]:
        case = plan["cases"][str(job["parent"])]
        action = case["actions"][job["action"]]
        receipt = read(root / f"branch-{job['index']:04d}" / "result.json")
        assert receipt["job"] == job and receipt["status"] == "complete"
        result = receipt["result"]
        assert result in ("1-0","0-1","1/2-1/2")
        score = .5 if result == "1/2-1/2" else float((result == "1-0") == (case["side"] == "white"))
        cell = returns[(case["index"], job["opponent"], action)]
        assert job["repeat"] not in cell
        cell[job["repeat"]] = score
    scores = {}
    for opponent in plan["opponents"]:
        totals = defaultdict(float)
        for row in rows:
            for arm, action in dict(native=row["native"], **row["first"]).items():
                cell = returns[(row["index"], opponent, action)]
                assert len(cell) == plan["repeats"]
                totals[arm] += sum(cell.values())
        scores[opponent] = dict(points=totals, denominator=len(rows)*plan["repeats"])
    return scores


def main():
    protocol = read(PROTOCOL)
    out = ROOT / protocol["output"]
    inputs = read(ROOT / "benchmarks/plans/local-native-planner-agreement-2026-11-16-v1.json")
    planner = read(ROOT / "benchmarks/plans/local-observation-planner-2026-11-15-v1.json")
    model, engine = (ROOT / planner[key] for key in ("model", "engine"))
    with compute_slot("multi-fidelity search of private board samples"):
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", dict(protocol=protocol, hashes={str(p.relative_to(ROOT)):sha(p) for p in
             (PROTOCOL,Path(__file__),ROOT/"research/multifidelity_world_search.py",ROOT/"research/observation_planner.py",model,engine)}))
        cohorts = {}
        for offset, panel in enumerate(("historical","fresh")):
            case_file, plan_file = inputs[panel]
            plan = read(ROOT / plan_file)
            specs = {r["spec"]["id"]:r["spec"] for r in read(ROOT / case_file) if r["status"]=="complete"}
            jobs = []
            for case in plan["cases"].values():
                private_path = ROOT / plan["discovery"] / case["id"] / (case["side"] + "-private.json")
                trace_path = ROOT / specs[case["id"]]["directory"] / "opponent.jsonl"
                jobs.append((case, private_path, trace_path, model, engine, SEED + offset*10000 + case["index"]))
            assert len(jobs)==(37,39)[offset]
            with ProcessPoolExecutor(max_workers=4) as workers:
                rows = []
                for row in workers.map(measure, jobs):
                    rows.append(row)
                    save(out / panel / (row["id"]+".json"),row)
            cohorts[panel] = rows,plan
        sealed = {k:[dict(id=r["id"],native=r["native"],**r["first"]) for r in rows]
                  for k,(rows,_) in cohorts.items()}
        save(out / "sealed.json", sealed)
        results = {}
        gate = True
        for panel,(rows,plan) in cohorts.items():
            means = {arm:np.mean([r["metrics"][arm] for r in rows],axis=0).tolist() for arm in ARM_NAMES}
            intervals = [paired_interval([(r["family"],r["metrics"]["corrected"][i]-r["metrics"]["plain"][i])
                                          for r in rows]) for i in (0,1)]
            scores = archived_points(rows,plan)
            gate &= intervals[0][1] < 0 and all(c<p for c,p in zip(means["corrected"],means["plain"]))
            if panel == "fresh":
                gate &= all(s["points"]["corrected"] >= max(s["points"]["native"],s["points"]["plain"]) for s in scores.values())
            results[panel] = dict(cases=len(rows), worlds=sum(r["worlds"] for r in rows), metrics=means,
                                  paired95CorrectedMinusPlain=intervals, points=scores,
                                  medianCheapSeconds=float(np.median([r["cheapSeconds"] for r in rows])),
                                  choiceChanges=sum(r["first"]["plain"]!=r["first"]["corrected"] for r in rows))
        save(out / "review.json", dict(panels=results, metricOrder=["pairwiseGapMse","simpleRegret"], passed=bool(gate),
                                      sealed=sha(out / "sealed.json")))
        print(json.dumps(results))


if __name__=="__main__":
    main()
