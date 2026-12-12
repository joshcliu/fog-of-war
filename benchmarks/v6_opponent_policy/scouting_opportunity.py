"""Check the physical opportunity to see a future capturer one own turn earlier."""
from collections import Counter
import gzip
import json
from pathlib import Path

from benchmarks.v6_common_action.material_review import chess, referee


def inspect(case, directory):
    turn = case["firstSustained"]
    if not turn or not turn["privateTurnAvailable"] or not turn["captured"] or turn["opponentSourceVisible"]:
        return None
    with gzip.open(directory / "replay.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    ply = turn["ply"]
    side = case["side"]
    focal = side == "white"
    reply = chess.Move.from_uci(turn["reply"])
    square = reply.from_square
    piece = frames[ply - 1]["board"][square]
    assert piece.lower() in "pnbrqk" and piece.isupper() != focal
    assert frames[ply - 2][side][square] == "?"
    row = dict(id=case["id"], arm=case["arm"], points=case["points"], capture=turn["reply"],
               piece=piece, square=chess.square_name(square), capturePly=ply, choices=[])
    if ply < 4 or any(f["board"][square] != piece for f in frames[ply - 4:ply]):
        return dict(row, status="not stationary through the earlier turn")
    board = referee.FowBoard()
    repetitions = Counter([referee.position_key(board)])
    for frame in frames[1:ply - 3]:
        board.push_uci(frame["move"])
        repetitions[referee.position_key(board)] += 1
    assert board.turn == focal and referee.observation(board, focal) == frames[ply - 4][side]
    original = frames[ply - 3]["move"]
    board.push_uci(original)
    assert referee.observation(board, focal) == frames[ply - 3][side]
    board.pop()
    if any(frame[side][square] == piece for frame in frames[ply - 4:ply - 2]):
        return dict(row, status="already observed on the earlier turn")
    row["earlierMove"] = original
    for move in referee.fow_moves(board):
        if move.uci() == original or board.is_capture(move):
            continue
        board.push(move)
        key = referee.position_key(board)
        repetitions[key] += 1
        if (referee.outcome(board, repetitions) is None
                and referee.observation(board, focal)[square] == piece
                and board.piece_at(move.to_square) is not None):
            can_take_scout = any(
                board.is_capture(r) and (r.to_square == move.to_square
                    or (board.is_en_passant(r) and move.to_square == r.to_square + (8 if focal else -8)))
                for r in referee.fow_moves(board)
            )
            if not can_take_scout:
                row["choices"].append(move.uci())
        repetitions[key] -= 1
        board.pop()
    return dict(row, status="quiet scouting option" if row["choices"] else "no such quiet option")


def review(directory):
    cases = json.loads((directory / "material-onset-review.json").read_bytes())["games"]
    results = []
    for case in cases:
        row = inspect(case, directory / "match" / case["id"])
        if row is not None:
            results.append(row)
    panels = {arm: dict(Counter(r["status"] for r in results if r["arm"] == arm))
              for arm in sorted({c["arm"] for c in cases})}
    return dict(games=len(cases), panels=panels, cases=results)


if __name__ == "__main__":
    import sys
    study = Path(sys.argv[1])
    result = review(study)
    with (study / "scouting-opportunity-review.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result["panels"]))
