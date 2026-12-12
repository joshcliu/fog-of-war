"""Postgame census of hidden replies that change which defenses lose the king."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import referee


def king_losing_defenses(board):
    losing = set()
    for move in referee.fow_moves(board):
        board.push(move)
        king = board.king(not board.turn)
        if king is None or board.is_attacked_by(board.turn, king):
            losing.add(move.uci())
        board.pop()
    return losing


def audit(row, frames, forecast):
    board = referee.FowBoard()
    counts = Counter({referee.position_key(board): 1})
    for frame in frames[1:-1]:
        board.push(board.parse_uci(frame["move"]))
        counts[referee.position_key(board)] += 1
    defender = row["side"] == 0
    color = "white" if defender else "black"
    assert board.turn != defender and frames[-1]["move"] == row["reply"]
    recorded = board.parse_uci(row["reply"])
    board.push(recorded)
    view = referee.observation(board, defender)
    assert view == frames[-1][color]
    legal = {move.uci() for move in referee.fow_moves(board)}
    baseline_losing = king_losing_defenses(board)
    board.pop()
    copies = []
    for move in referee.fow_moves(board):
        board.push(move)
        key = referee.position_key(board)
        counts[key] += 1
        if (not referee.outcome(board, counts)
                and referee.observation(board, defender) == view
                and {m.uci() for m in referee.fow_moves(board)} == legal):
            losing = king_losing_defenses(board)
            copies.append((move.uci(), losing))
        counts[key] -= 1
        board.pop()
    assert any(m == row["reply"] and loss == baseline_losing for m, loss in copies)
    examples = []
    for move, loss in copies:
        if move != row["reply"] and loss != baseline_losing:
            examples.append({
                "move": move,
                "forecastMass": forecast.get(move, 0),
                "newKingLosingDefenses": sorted(loss - baseline_losing),
                "newlySurvivingDefenses": sorted(baseline_losing - loss),
            })
    common = legal.difference(*(bad for _, bad in copies))
    return {"index": row["index"], "defender": color, "actual": row["reply"],
            "actualMass": forecast.get(row["reply"], 0), "aliasMoves": len(copies),
            "legalDefenses": len(legal), "commonKingSurvivingDefenses": len(common),
            "differentDefenses": examples}


def main():
    source = ROOT / "results/sketch5-v8-live-reply-forecasts-2026-11-27-v1"
    rows = []
    for line in (source / "forks-closed.jsonl").read_text().splitlines():
        record = json.loads(line)["row"]
        if record["reason"] != "graded" or record["reply"] == "END":
            continue
        origin = source / "forks" / str(record["index"])
        with gzip.open(origin / "prefix.json.gz", "rt") as stream:
            frames = json.load(stream)["frames"]
        forecast = json.loads((origin / "forecast.json").read_text())["models"]["full"]
        rows.append(audit(record, frames, forecast))
    totals = {}
    for color in ("white", "black", "both"):
        part = [r for r in rows if color == "both" or r["defender"] == color]
        ambiguous = [r for r in part if r["aliasMoves"] > 1]
        totals[color] = {
            "positions": len(part), "ambiguous": len(ambiguous),
            "differentImmediateKingDefenses": sum(bool(r["differentDefenses"]) for r in ambiguous),
            "alternativeMakesSomeOtherwiseSafeDefenseLose": sum(
                any(a["newKingLosingDefenses"] for a in r["differentDefenses"]) for r in ambiguous),
            "noCommonKingSurvivingDefense": sum(r["commonKingSurvivingDefenses"] == 0 for r in ambiguous),
        }
    print(json.dumps({"source": source.name, "summary": totals, "positions": rows}, indent=2))


if __name__ == "__main__":
    main()
