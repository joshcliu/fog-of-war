"""Predict replies from private roots before opening the paired game outcomes."""
import argparse
from collections import defaultdict
import math
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import MODEL, RATES, root_weights, tracker
from benchmarks.strategic_options.reserve_panel import LOCAL
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import ending, reply_edges
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT / "benchmarks/plans/sketch5-history-plan-choices-2026-11-17-v1.json"
OUT = ROOT / "results/local-history-plan-reply-forecast-2026-11-17-v1"
TERMINAL = "game ended"


def forecast(case, move, odds, head):
    prior = tracker(case["side"] == "white")
    for view in case["views"]:
        prior.observe(view)
    roots = case["row"]["roots"]
    live = []
    for fen, weight in zip(roots, root_weights(prior, roots), strict=True):
        board = FowBoard(fen)
        if ending(board, board.turn) is None:
            live.append((board, weight))
    mass = sum(w for _, w in live)
    assert mass > 0
    forecasts = {name: defaultdict(float) for name in ("uniform", "modeled")}
    for board, weight in live:
        side = board.turn
        first = board.parse_uci(move)
        assert first in fow_moves(board)
        board.push(first)
        if ending(board, side) is not None:
            for dist in forecasts.values():
                dist[TERMINAL] += weight / mass
            continue
        legal = fow_moves(board)
        for reply in legal:
            forecasts["uniform"][reply.uci()] += weight / (mass * len(legal))
        for reply, probability in reply_edges(board, odds, head):
            forecasts["modeled"][reply.uci()] += weight * probability / mass
    for dist in forecasts.values():
        assert abs(sum(dist.values()) - 1) < 1e-10
    return forecasts


def seal():
    protocol = read(PLAN)
    records = {(c["folder"], c["row"]["ply"]): c for c in read(LOCAL / "private.json")}
    odds_path, head_path = model_paths()
    odds, head = read(odds_path), read(head_path)["weights"]
    predictions = {}
    for key, c in protocol["cases"].items():
        case = records[c["sourceFolder"], c["ply"]]
        assert case["side"] == c["side"] and case["row"]["move"] == c["actions"][0]
        predictions[key] = {a: forecast(case, a, odds, head) for a in c["actions"]}
    inputs = [PLAN, LOCAL / "private.json", Path(__file__), MODEL, RATES, odds_path, head_path]
    OUT.mkdir(exist_ok=False)
    save(OUT / "predictions.json", predictions)
    save(OUT / "protocol.json", {
        "population": "Both sealed actions in every history-plan intervention. No outcome or opposing private view from any actual game enters the forecast.",
        "scoring": "Use the first actual reply or game ended. Compare exact move log loss (probability floor 1e-6), top-one accuracy, support, and where the forecast predicts an immediate end. Report per-origin mean differences and both opponents separately. No promotion rule.",
        "limitation": "No prior repetition counts for hypothetical worlds. Each prediction integrates over the live sampled boards only.",
        "hashes": {str(p.relative_to(ROOT)): sha(p) for p in inputs}, "forecastHash": sha(OUT / "predictions.json")})


def score():
    forecasts = read(OUT / "predictions.json")
    header = read(OUT / "protocol.json")
    assert sha(OUT / "predictions.json") == header["forecastHash"]
    for name, digest in header["hashes"].items():
        assert sha(ROOT / name) == digest
    plan = read(PLAN)
    audit = read(ROOT / plan["output"] / "challenger-review.json")
    rows = []
    for branch in audit["branches"]:
        moves = branch["openingMoves"]
        observed = moves[1] if len(moves) > 1 else TERMINAL
        predictions = forecasts[str(branch["origin"])][moves[0]]
        row = dict(origin=branch["origin"], first=moves[0], opponent=branch["opponent"],
                   repeat=branch["repeat"], observed=observed)
        for name, dist in predictions.items():
            p = dist.get(observed, 0.)
            row[name] = dict(logLoss=-math.log(max(1e-6, p)), supported=p > 0,
                             top=max(sorted(dist), key=dist.get) == observed, actualMass=p)
        rows.append(row)
    assert len(rows) == len(plan["jobs"])
    summary = {}
    for op in [*plan["opponents"], "all"]:
        selected = [r for r in rows if op == "all" or r["opponent"] == op]
        summary[op] = {name: dict(logLoss=mean(r[name]["logLoss"] for r in selected),
                                  top=sum(r[name]["top"] for r in selected),
                                  supported=sum(r[name]["supported"] for r in selected),
                                  decisions=len(selected)) for name in ("uniform", "modeled")}
    diffs = defaultdict(list)
    for r in rows:
        diffs[r["origin"]].append(r["modeled"]["logLoss"] - r["uniform"]["logLoss"])
    results = dict(summary=summary, originLogLossChange={k: mean(v) for k,v in diffs.items()},
                   ended=sum(r["observed"] == TERMINAL for r in rows),
                   expectedEnds=sum(forecasts[str(r["origin"])][r["first"]]["modeled"].get(TERMINAL, 0) for r in rows),
                   forecastHash=header["forecastHash"], gameReviewHash=sha(ROOT / plan["output"] / "challenger-review.json"),
                   rows=rows)
    path = OUT / "scores.json"
    if path.exists():
        assert read(path)["rows"] == rows
    else:
        save(path, results)
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["seal", "score"])
    args = parser.parse_args()
    with compute_slot("conditional reply predictions from sealed private roots"):
        (seal if args.stage == "seal" else score)()
