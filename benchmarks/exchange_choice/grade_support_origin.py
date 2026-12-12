"""Postgame attribution of true-placement coverage to the logged draw and its size."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.exchange_choice.private_posterior import ID
from benchmarks.exchange_choice.terminal_rules_audit import referee_points
from benchmarks.submission_composition.study import read, save, sha


def signature(board):
    return (board.pawns, board.knights, board.bishops, board.rooks, board.queens,
            board.kings, board.occupied_co[chess.WHITE])


def piece_layout(frame):
    board = chess.BaseBoard(None)
    for square, symbol in enumerate(frame["board"]):
        if symbol != "-":
            board.set_piece_at(square, chess.Piece.from_symbol(symbol))
    return signature(board)


def first_reached(roots, move, frames, side):
    start, post_own, reached = frames
    target = piece_layout(reached)
    seen = set()
    for index, fen in enumerate(roots, 1):
        if fen in seen:
            continue
        seen.add(fen)
        board = FowBoard(fen)
        assert observation(board, side) == start[chess.COLOR_NAMES[side]]
        if referee_points(board, side) is not None:
            continue
        board.push(move)
        if observation(board, side) != post_own[chess.COLOR_NAMES[side]] or referee_points(board, side) is not None:
            continue
        for reply in list(fow_moves(board)):
            board.push(reply)
            if (signature(board) == target and observation(board, side) == reached[chess.COLOR_NAMES[side]]
                    and referee_points(board, side) is None):
                return index
            board.pop()
    return None


def grade_game(args):
    spec, requested = args
    trace = {v["ply"]: v for v in map(json.loads, (ROOT / spec["trace"]).read_text().splitlines())}
    frames = read(ROOT / spec["replay"])["frames"]
    side = spec["side"] == "white"
    rows = []
    for ply, expected in requested:
        row = trace[ply]
        roots = list(row["roots"])
        # One private-data-independent nested ordering for every breadth.
        seed = hashlib.sha256(f"support-origin-v1/{spec['game']}/{ply}".encode()).digest()
        random.Random(seed).shuffle(roots)
        assert len(roots) <= 128 and row["move"] == frames[ply + 1]["move"]
        target = piece_layout(frames[ply])
        prior = next((i for i, fen in enumerate(roots, 1) if signature(FowBoard(fen)) == target), None)
        after = first_reached(roots, chess.Move.from_uci(row["move"]), frames[ply:ply + 3], side)
        assert (after is not None) == expected
        rows.append(dict(game=spec["game"], ply=ply, recordedBelief=row["currentWorlds"], sampled=len(roots),
                         firstInitialPlacement=prior, firstSuccessorPlacement=after))
    return rows


def main():
    plan = read(ROOT / f"benchmarks/plans/{ID}.json")
    grade_path = ROOT / f"results/{ID.replace('sketch5-', 'local-')}-review.json"
    review = read(grade_path)
    study = ROOT / plan["output"]
    assert sha(study / "posteriors.json") == review["receipt"]["posteriors"]
    assert all(sha(ROOT / k) == v for k, v in plan["remoteHashes"].items())
    cases = {(r["game"], r["ply"]): r["truthPresent"] for r in review["cases"]}
    eligible = [r for r in read(study / "posteriors.json") if r["status"] in ("sealed", "no compatible root successor")]
    tasks = [(s, [(r["ply"], cases.get((r["game"], r["ply"]), False)) for r in eligible if r["game"] == s["game"]])
             for s in plan["test"]]
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows = [r for batch in pool.map(grade_game, tasks) for r in batch]
    totals = {}
    for k in (32, 64, 128):
        both = Counter((r["firstInitialPlacement"] is not None and r["firstInitialPlacement"] <= k,
                        r["firstSuccessorPlacement"] is not None and r["firstSuccessorPlacement"] <= k) for r in rows)
        totals[k] = dict(initial=sum(n for (x, _), n in both.items() if x),
                         successor=sum(n for (_, y), n in both.items() if y),
                         initiallyMissingButReached=both[False, True], initiallyPresentButLost=both[True, False])
    result = dict(rows=rows, count=len(rows), nestedPrefixes=totals,
                  largerBeliefThanRecordedDraw=sum(r["recordedBelief"] > r["sampled"] for r in rows),
                  code=sha(Path(__file__)), referenceGrade=sha(grade_path))
    out = ROOT / "results/local-defensive-belief-support-origin-2026-11-18-v1.json"
    if out.exists():
        assert read(out) == json.loads(json.dumps(result))
    else:
        save(out, result)
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}))


if __name__ == "__main__":
    with compute_slot("trace nested root coverage after sealed belief diagnostics"):
        main()
