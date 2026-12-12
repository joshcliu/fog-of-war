"""Forecast queen exposure from private histories, then grade the sealed forecasts."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_archived_choice_forks.capture_census import capture_options
from benchmarks.v6_archived_choice_forks.opening_review import chess, referee
from benchmarks.v6_archived_choice_forks.recapture_values import learned_weights, sha

MODELS = {str(seed): ROOT / f"results/local-raw-root-scorer-2026-11-13-v1/raw-{seed}.npz"
          for seed in (2101132001, 2101132002)}
OUTPUT = ROOT / "results/local-v6-queen-risk-panel-2026-11-21-v1"


def enumerate_private(color, views, own):
    initial = referee.FowBoard()
    assert referee.observation(initial, color) == views[0]
    boards = {referee.position_key(initial): initial}
    for ply, view in enumerate(views[1:], 1):
        kept = {}
        for board in boards.values():
            for move in referee.fow_moves(board):
                if board.turn == color and move.uci() != own[(ply - 1) // 2]:
                    continue
                child = board.copy(stack=False)
                child.push(move)
                if referee.observation(child, color) == view:
                    kept[referee.position_key(child)] = child
                    if len(kept) > 2048:
                        return None
        boards = kept
    return list(boards.values())


def exposed(board, action):
    child = board.copy(stack=False)
    assert action in referee.fow_moves(child)
    child.push(action)
    # A capture resets the halfmove clock and cannot repeat an earlier board.
    if referee.outcome(child, Counter()):
        return False
    return any(m.to_square == action.to_square and child.piece_type_at(m.from_square) != chess.QUEEN
               for m in referee.fow_moves(child))


def forecast(color, views, own, receipts):
    for index in range(4 + int(not color), min(20, len(views)), 2):
        opportunities = capture_options(views[index], views[index - 1], color)
        if not opportunities:
            continue
        options = [chess.Move(source, target) for target, sources in opportunities.items()
                   for source, piece in sources.items() if piece == chess.QUEEN]
        row = {"ply": index + 1}
        if len(options) != 1:
            return row | {"skip": "multiple queen captures"}
        turn = index // 2 + 1
        prefix = [receipts.get(t) for t in range(1, turn + 1)]
        if any(r is None or r.get("positions") is None for r in prefix):
            return row | {"skip": "missing private receipt"}
        last = prefix[-1]
        if not 2 <= last["positions"] <= 256 or max(r["positions"] for r in prefix) > 256 or last.get("approximateBelief", True):
            return row | {"skip": "native size or approximation"}
        boards = enumerate_private(color, views[:index + 1], own)
        if boards is None or len(boards) != last["positions"]:
            return row | {"skip": "reconstruction cap or count mismatch"}
        action = options[0]
        labels = np.array([exposed(b, action) for b in boards])
        predictions = {"uniform": float(labels.mean())}
        for name, model in MODELS.items():
            weights = learned_weights(views[:index + 1], own, boards, model, color)
            predictions[name] = float(np.dot(weights, labels))
        return row | {"move": action.uci(), "boards": len(boards), "prediction": predictions}
    return {"skip": "no private capture opportunity"}


def seal():
    rows, hashes = [], {}
    for cohort in ("covered-solve", "sibling-scores-matches"):
        matches = ROOT / f"results/sketch5-v6-{cohort}-2026-11-21-v1/match"
        paths = sorted(matches.glob("control-*/replay.json.gz"))
        assert len(paths) == 50
        for path in paths:
            with gzip.open(path, "rt") as stream:
                frames = json.load(stream)["frames"]
            hashes[str(path.relative_to(ROOT))] = sha(path)
            for color, side in ((True, "white"), (False, "black")):
                trace = path.with_name(side + ".jsonl.gz")
                hashes[str(trace.relative_to(ROOT))] = sha(trace)
                with gzip.open(trace, "rt") as stream:
                    receipts = {r["decision"]: r for r in map(json.loads, stream)}
                own = [f["move"] for f in frames[1 + int(not color)::2]]
                # Only moves earlier than the decision are consulted by forecast.
                row = forecast(color, [f[side] for f in frames[:-1]], own, receipts)
                rows.append(dict(path=str(path.relative_to(ROOT)), cohort=cohort, side=side,
                                 seed=int(path.parent.name.split("-")[1])) | row)
    with (OUTPUT / "forecasts.json").open("x") as stream:
        json.dump(dict(rows=rows, files=hashes, models={k: sha(v) for k, v in MODELS.items()}), stream)


def grade():
    file = OUTPUT / "forecasts.json"
    forecasts = json.loads(file.read_text())
    groups = defaultdict(list)
    graded = []
    skips = Counter()
    for row in forecasts["rows"]:
        if "skip" in row:
            skips[row["skip"]] += 1
            continue
        path = ROOT / row["path"]
        assert sha(path) == forecasts["files"][row["path"]]
        with gzip.open(path, "rt") as stream:
            frames = json.load(stream)["frames"]
        board = referee.FowBoard()
        for frame in frames[1:row["ply"]]:
            board.push_uci(frame["move"])
        truth = int(exposed(board, chess.Move.from_uci(row["move"])))
        groups[row["cohort"], row["seed"]].append([(p - truth) ** 2 for p in row["prediction"].values()])
        graded.append(row | {"actualExposure": truth})
    group_scores = np.array([np.mean(scores, axis=0) for scores in groups.values()])
    means = group_scores.mean(axis=0)
    draws = np.random.default_rng(2244113377).integers(len(groups), size=(8192, len(groups)))
    sampled = group_scores[draws].mean(axis=1)
    report = {}
    for i, name in enumerate(MODELS, 1):
        interval = np.quantile(sampled[:, 0] - sampled[:, i], [.025, .975]).tolist()
        report[name] = dict(brier=means[i], gain=means[0] - means[i], paired95=interval,
                            changed=sum(abs(r["prediction"][name] - r["prediction"]["uniform"]) > 1e-9 for r in graded))
    positives = sum(r["actualExposure"] for r in graded)
    qualified = len(groups) >= 20 and positives >= 5 and all(r["gain"] >= .01 and r["paired95"][0] > 0 for r in report.values())
    summary = dict(forecastSha=sha(file), eligible=len(graded), groups=len(groups), positives=positives,
                   skips=dict(skips), baseline=means[0], models=report, qualified=bool(qualified))
    for name, data in (("graded", graded), ("summary", summary)):
        with (OUTPUT / (name + ".json")).open("x") as stream:
            json.dump(data, stream, indent=2)


if __name__ == "__main__":
    OUTPUT.mkdir(exist_ok=False)
    with compute_slot("v6-queen-risk-panel"):
        seal()
        grade()
