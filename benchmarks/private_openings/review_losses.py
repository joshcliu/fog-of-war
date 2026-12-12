"""Postgame sensitivity to the opponent's recorded reply before two known losses."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def review(folder, pins, last):
    paths = [folder / "replay.json", folder / "candidate.jsonl"]
    for path in paths:
        assert sha(path) == pins[str(path.relative_to(ROOT))]
    replay = read(paths[0])
    logs = {r["ply"]: r for r in map(json.loads, paths[1].read_text().splitlines())}
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    rows = []
    for ply, frame in enumerate(replay["frames"][:-1]):
        assert observation(board, False) == frame["black"]
        own = chess.Move.from_uci(replay["frames"][ply + 1]["move"])
        if ply in (last - 6, last - 4, last - 2, last):
            log = logs[ply]
            assert log["move"] == own.uci() and board.turn == chess.BLACK
            counts = log["kingGuard"].get("counts", {})
            piece = board.piece_at(own.from_square).symbol()
            row = dict(ply=ply, actualMove=own.uci(), piece=piece, visibleChange=frame["black"] != replay["frames"][ply-1]["black"],
                       belief=log["currentWorlds"], coverage=log["snapshot"]["coverage"], roots=len(log["roots"]),
                       source=log["source"], blackKing=chess.square_name(board.king(False)), actualRisk=counts.get(own.uci()))
            if ply < last:
                reply = chess.Move.from_uci(replay["frames"][ply + 2]["move"])
                assert board.piece_at(reply.from_square) is not None or reply.from_square == own.to_square
                row.update(recordedReply=reply.uci(), enemyOriginVisible=frame["black"][reply.from_square] != "?")
                variants = {}
                for choice in fow_moves(board):
                    trial = board.copy(stack=False)
                    trial.push(choice)
                    h = reps.copy()
                    h[position_key(trial)] += 1
                    first = outcome(trial, h)
                    if first:
                        label = "terminal " + first[0]
                    elif reply not in fow_moves(trial):
                        label = "recorded reply unavailable"
                    else:
                        trial.push(reply)
                        h[position_key(trial)] += 1
                        terminal = outcome(trial, h)
                        if terminal:
                            label = "terminal after reply " + terminal[0]
                        else:
                            label = ("attacked" if trial.is_attacked_by(True, trial.king(False)) else "safe on this reply")
                    variants[choice.uci()] = label
                row["actualContinuation"] = variants[own.uci()]
                row["replyOutcomes"] = dict(Counter(variants.values()))
                row["otherSafeOnSameReply"] = {m:counts.get(m) for m,s in variants.items() if s=="safe on this reply" and m!=own.uci()}
            rows.append(row)
        board.push(own)
        reps[position_key(board)] += 1
    return rows


if __name__ == "__main__":
    evidence = read(ROOT / "benchmarks/plans/local-submission-material-history-2026-11-13-v1.json")
    with compute_slot("postgame before two concealed threats"):
        by_game = {}
        for name, ply in [("population-misty-idle-101220203-black",77), ("population-misty-resolve-101220108-black",137)]:
            folder, = (f for f in evidence["gameFolders"] if name in f)
            by_game[name] = review(ROOT / folder, evidence["hashes"], ply)
        save(ROOT / "results/local-private-opening-policy-2026-11-14-v2/preceding-losses.json", by_game)
        for name, rows in by_game.items():
            print(name, [(r["ply"],r["actualMove"],r.get("recordedReply"),r.get("actualContinuation"),
                          list(r.get("otherSafeOnSameReply",{}).items())[:6],r["actualRisk"]) for r in rows])
