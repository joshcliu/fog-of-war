"""Compare sealed v7 reply forecasts with direct material opportunities after its move."""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import chess
import referee


VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}


def audit_position(folder, row):
    with gzip.open(folder / "prefix.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    forecast = json.loads((folder / "forecast.json").read_bytes())["models"]["full"]
    board = referee.FowBoard()
    repetitions = Counter([referee.position_key(board)])
    prior_gain = 0
    for frame in frames[1:-1]:
        action = board.parse_uci(frame["move"])
        victim = board.piece_type_at(action.to_square)
        prior_gain = 1 if board.is_en_passant(action) else VALUES.get(victim, 0)
        if action.promotion:
            prior_gain += VALUES[action.promotion] - 1
        board.push(action)
        repetitions[referee.position_key(board)] += 1
    assert frames[-2]["move"] == row["move"] and frames[-1]["move"] == row["reply"]
    assert board.turn == bool(row["side"]) and referee.outcome(board, repetitions) is None
    assert abs(sum(forecast.values()) - 1) < 1e-6
    assert abs(forecast.get(row["reply"], 0) - row["scores"]["full"]["probability"]) < 1e-6
    moves = referee.fow_moves(board)
    assert any(move.uci() == row["reply"] for move in moves)
    clean = {}
    for move in moves:
        victim = board.piece_at(move.to_square)
        if not victim or victim.color == board.turn or victim.piece_type in (chess.PAWN, chess.KING):
            continue
        board.push(move)
        key = referee.position_key(board)
        repetitions[key] += 1
        if referee.outcome(board, repetitions) is None:
            if not any(reply.to_square == move.to_square for reply in referee.fow_moves(board)):
                clean[move.uci()] = victim.symbol()
        repetitions[key] -= 1
        board.pop()
    squares = {m[2:4] for m in clean}
    net = {m for m, piece in clean.items() if VALUES[chess.Piece.from_symbol(piece).piece_type] - prior_gain >= 3}
    net_squares = {m[2:4] for m in net}
    return dict(index=row["index"], defender=("white", "black")[row["side"]],
                move=row["move"], actualReply=row["reply"], captures=clean,
                forecastMass=sum(forecast.get(m, 0) for m in clean), taken=row["reply"] in clean,
                sameTargetMass=sum(p for m,p in forecast.items() if m[2:4] in squares),
                valueGainedOnPrecedingMove=prior_gain, netCaptures=sorted(net),
                netTargetMass=sum(p for m,p in forecast.items() if m[2:4] in net_squares))


def summarize(rows):
    offered = [r for r in rows if r["captures"]]
    missed = [r for r in offered if r["forecastMass"] <= .01]
    net = [r for r in rows if r["netCaptures"]]
    net_missed = [r for r in net if r["netTargetMass"] <= .01]
    return dict(positions=len(rows), opportunities=len(offered), taken=sum(r["taken"] for r in offered),
                atMostOnePercent=len(missed), lowMassTaken=sum(r["taken"] for r in missed),
                lowMassAnyOrigin=sum(r["sameTargetMass"] <= .01 for r in offered),
                netThree=len(net), netThreeTaken=sum(r["actualReply"] in r["netCaptures"] for r in net),
                netThreeLowTargetMass=len(net_missed),
                netThreeLowTargetTaken=sum(r["actualReply"] in r["netCaptures"] for r in net_missed))


if __name__ == "__main__":
    source = ROOT / "results/sketch5-v8-live-reply-forecasts-2026-11-27-v1"
    ledger = (source / "forks-closed.jsonl").read_bytes()
    rows = []
    for line in ledger.splitlines():
        record = json.loads(line)["row"]
        if record["reason"] == "graded" and record["reply"] != "END":
            rows.append(audit_position(source / "forks" / str(record["index"]), record))
    assert len({r["index"] for r in rows}) == len(rows)
    print(json.dumps(dict(ledgerSha256=hashlib.sha256(ledger).hexdigest(),
                          all=summarize(rows), byDefender={color:summarize(
                              [r for r in rows if r["defender"] == color]) for color in ("white", "black")},
                          rows=rows), indent=2))
