"""Audit terminal moves, contemporaneous private sightings and model rankings in the matched games."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
import torch
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read, save, sha
from research.search_apprentice import ApprenticeSeat

STUDY = "sketch5-apprentice-native-games-2026-11-16-v1"


@torch.inference_mode()
def last_move(g, replay, path):
    board = FowBoard()
    seat = ApprenticeSeat(g["white"], path)
    private_side = "white" if g["white"] else "black"
    frames = replay["frames"]
    counts = Counter({position_key(board): 1})
    for i, (before, after) in enumerate(zip(frames, frames[1:])):
        observed = before[private_side]
        assert observed == observation(board, g["white"])
        seat.history.observe(observed)
        mover = board.turn
        played = chess.Move.from_uci(after["move"])
        if i == len(frames) - 2:
            last = {"ply": i + 1, "mover": "white" if mover else "black", "move": played.uci(),
                    "sequence": [f["move"] for f in frames[max(1, i - 4):]]}
            mover_view = observation(board, mover)
            legal = sorted(fow_moves(board), key=lambda m: m.uci())
            exposed = targets(board, legal)
            last["trulySafeChoices"] = int((exposed == 0).sum())
            last["legal"] = len(legal)
            if mover == g["white"]:
                inputs = seat.history.encode(legal)
                pi, risk, _ = seat.model(*(torch.from_numpy(x)[None] for x in inputs))
                scores = seat.model.played(pi, risk, torch.ones_like(risk, dtype=torch.bool))[0]
                ranked = scores.argsort(descending=True, stable=True).tolist()
                assert legal[ranked[0]] == played
                last["predictedExposure"] = float(risk[0, ranked[0]].sigmoid())
                first_safe = next(((rank, j) for rank, j in enumerate(ranked, 1) if not exposed[j]), None)
                if first_safe is not None:
                    rank, j = first_safe
                    last["firstSafeInRanking"] = {"rank": rank, "move": legal[j].uci()}
        if mover == g["white"]:
            seat.history.record_move(played)
        board.push(played)
        counts[position_key(board)] += 1
    last["positionOccurrences"] = counts[position_key(board)]
    if replay["reason"] == "King capturable":
        king = board.king(mover)
        assert king is not None
        last["kingSquare"] = chess.square_name(king)
        last["attackers"] = [
            {"piece": board.piece_at(sq).symbol(), "square": chess.square_name(sq),
             "squareVisibleBeforeMove": mover_view[sq] != "?"} for sq in board.attackers(board.turn, king)
        ]
        assert last["attackers"]
    return last


def main():
    study = ROOT / "results" / STUDY
    p = read(study / "protocol.json")
    final = read(study / "review.json")
    fit = read(ROOT / p["fitReview"])
    rows = []
    torch.set_num_threads(1)
    for g in p["games"]:
        folder = study / g["id"] / "game"
        score = read(folder / "score.json")
        audit = read(folder / "audit.json")
        replay = read(folder / "replay.json")
        model = ROOT / p["models"][g["arm"]]
        assert score["spec"] == g and score["failedSide"] is None
        assert sha(model) == fit["checkpointHashes"][g["arm"]]
        last = last_move(g, replay, model)
        assert last["ply"] == audit["plies"]
        rows.append(dict(id=g["id"], arm=g["arm"], points=score["points"], reason=score["reason"],
                         replaySha256=sha(folder / "replay.json"), **last))
    for arm, totals in final["arms"].items():
        assert sum(r["points"] for r in rows if r["arm"] == arm) == totals["points"]
    losses = [r for r in rows if r["points"] == 0 and r["reason"] == "King capturable"]
    metrics = {
        "fullGames": len(rows), "kingLosses": len(losses),
        "avoidableOnActualBoard": sum(r["trulySafeChoices"] > 0 for r in losses),
        "visibleAttackerBeforeMove": sum(any(a["squareVisibleBeforeMove"] for a in r["attackers"]) for r in losses),
        "totalPlies": sum(r["ply"] for r in rows),
    }
    out = ROOT / "results/local-apprentice-game-review-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    save(out / "review.json", dict(metrics=metrics, games=rows))
    print(json.dumps(metrics))


if __name__ == "__main__":
    with compute_slot("review apprentice terminal decisions and both private views"):
        main()
