"""Explore whether the previous private roots could have represented the attack before the last move."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.submission_composition.study import read, save


def can_take_king(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def forecast(roots, side, view, action):
    # All proposals are generated before reading either the referee position or the reply.
    replies = Counter()
    support = live = any_threat = 0
    move = chess.Move.from_uci(action)
    for fen, frequency in Counter(roots).items():
        board = FowBoard(fen)
        if board.turn != side or observation(board, side) != view or move not in fow_moves(board):
            continue
        support += frequency
        board.push(move)
        if can_take_king(board) or board.halfmove_clock >= 100:
            continue
        live += frequency
        found = False
        for reply in fow_moves(board):
            board.push(reply)
            if board.is_check() and not can_take_king(board) and board.halfmove_clock < 100:
                replies[reply.uci()] += frequency
                found = True
            board.pop()
        any_threat += found * frequency
    return dict(sampled=len(roots), compatible=support, surviving=live, anyThreatRoots=any_threat,
                checkingReplies=dict(replies))


def examine(spec, row, frames, role):
    side = spec["color"] == "white"
    ply = row["ply"]
    assert frames[ply + 1]["move"] == row["move"]
    private = forecast(row["roots"], side, frames[ply][spec["color"]], row["move"])
    actual = FowBoard()
    for frame in frames[1:ply + 3]:
        actual.push_uci(frame["move"])
    incoming = frames[ply + 2]["move"]
    assert actual.turn == side and observation(actual, side) == frames[ply + 2][spec["color"]]
    return dict(id=spec["id"], seed=spec["seed"], color=spec["color"], opponent=spec["opponent"],
                role=role, priorPly=ply, move=row["move"], incoming=incoming, actualUnderAttack=actual.is_check(),
                sameReplyThreatRoots=private["checkingReplies"].get(incoming, 0), **private)


def review(output, arm):
    plan = read(output / "protocol.json")
    assert read(output / "review.json")["failures"] == 0
    cases = []
    for spec in plan["games"]:
        if spec["stage"] != "population" or spec["arm"] != arm:
            continue
        folder = output / arm / spec["id"] / "game"
        game = read(folder / "summary.json")
        frames = read(folder / "replay.json")["frames"]
        rows = metrics(folder / "candidate.jsonl")
        ordinary = [row for row in rows if row["ply"] >= 12 and row["ply"] + 2 < rows[-1]["ply"]]
        if ordinary:
            pick = min(ordinary, key=lambda row: hashlib.sha256(f"threat-reply-reference/{spec['id']}/{row['ply']}".encode()).digest())
            cases.append(examine(spec, pick, frames, "reference"))
        if game["score"] == 0 and game["reason"] == "King capturable" and len(rows) >= 2:
            assert rows[-2]["ply"] == rows[-1]["ply"] - 2
            cases.append(examine(spec, rows[-2], frames, "beforeLoss"))
    summary = defaultdict(Counter)
    for c in cases:
        group = summary[c["role"]]
        group.update(positions=1, priorEmpty=(c["sampled"] == 0), realChecks=c["actualUnderAttack"],
                     anyPossibleCheck=(c["anyThreatRoots"] > 0),
                     sameRealCheckInPriorRoots=(c["actualUnderAttack"] and c["sameReplyThreatRoots"] > 0),
                     priorSupportForOtherCheckingLine=(c["anyThreatRoots"] > 0 and not c["actualUnderAttack"]))
    result = dict(arm=arm, summary=summary, cases=cases,
                  interpretation="Descriptive feasibility before pruning by native value or search budget. Other repetition histories are unknown in the sampled FEN. Reference rows are one hashed interior decision per eligible game.")
    target = output / (arm + "-previous-king-threats.json")
    if target.exists():
        assert read(target) == result
    else:
        save(target, result)
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("inspect represented threats one decision earlier"):
        review(Path(sys.argv[1]), sys.argv[2])
