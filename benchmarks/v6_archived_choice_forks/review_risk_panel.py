"""Regrade each sealed exposure using attack geometry and count repeated histories."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_archived_choice_forks.opening_review import chess, referee
from benchmarks.v6_archived_choice_forks.queen_risk_panel import OUTPUT


def run():
    seal = (OUTPUT / "forecasts.json").read_bytes()
    protocol = json.loads(seal)
    summary = json.loads((OUTPUT / "summary.json").read_bytes())
    assert hashlib.sha256(seal).hexdigest() == summary["forecastSha"]
    histories, seeds = defaultdict(list), defaultdict(list)
    labels = Counter()
    for row in protocol["rows"]:
        if "skip" in row:
            continue
        with gzip.open(ROOT / row["path"], "rt") as stream:
            frames = json.load(stream)["frames"][:row["ply"]]
        board = referee.FowBoard()
        for frame in frames[1:]:
            board.push_uci(frame["move"])
        action = chess.Move.from_uci(row["move"])
        side = board.turn
        assert side == (row["side"] == "white")
        assert board.piece_type_at(action.from_square) == chess.QUEEN and board.is_capture(action)
        board.push(action)
        attackers = board.attackers(board.turn, action.to_square) & ~board.pieces(chess.QUEEN, board.turn)
        label = bool(attackers and referee.outcome(board, Counter()) is None)
        labels[int(label)] += 1
        errors = [(p - label) ** 2 for p in row["prediction"].values()]
        transcript = {"side": side, "views": [f[row["side"]] for f in frames],
                      "own": [f["move"] for f in frames[1 + int(not side)::2]]}
        key = hashlib.sha256(json.dumps(transcript, sort_keys=True).encode()).hexdigest()
        histories[key].append(errors)
        seeds[row["cohort"], row["seed"]].append(errors)
    scores = np.mean([np.mean(e, axis=0) for e in seeds.values()], axis=0)
    expected = [summary["baseline"]] + [m["brier"] for m in summary["models"].values()]
    assert np.allclose(scores, expected, rtol=0, atol=1e-12) and labels[1] == summary["positives"]
    history_scores = np.mean([np.mean(e, axis=0) for e in histories.values()], axis=0)
    return dict(seeds=len(seeds), labels=dict(labels), histories=len(histories),
                frequencies=sorted(map(len, histories.values()), reverse=True),
                seedWeightedBrier=scores.tolist(), historyWeightedBrier=history_scores.tolist(),
                order=["uniform", *summary["models"]])


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
