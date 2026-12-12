"""Grade what Black could see immediately after each proposed White move."""
from collections import Counter
from pathlib import Path
import json
import sys

sys.path.insert(0, "/mnt/md0/jcliu/fow-arena-route/src")
import referee as ref
import chess


def analyze(row):
    board = ref.FowBoard()
    seen = Counter({ref.position_key(board): 1})
    for move in row["moves"]:
        board.push(board.parse_uci(move))
        seen[ref.position_key(board)] += 1
    if board.fen(en_passant="fen", promoted=True) != row["fen"]:
        raise ValueError("Endpoint mismatch")
    if board.piece_at(chess.C8) == chess.Piece(chess.ROOK, chess.BLACK):
        return None
    before = ref.observation(board, chess.BLACK)
    move_views = {}
    for move in ref.fow_moves(board):
        board.push(move)
        k = ref.position_key(board)
        seen[k] += 1
        if ref.outcome(board,seen) is None:
            move_views[move.uci()] = ref.observation(board, chess.BLACK)
        seen[k] -= 1
        board.pop()
    result = dict(rootId=row["rootId"], fen=row["fen"], suffix=row["suffix"], prior=row["prior"])
    for name in ("d7d8", "g6g1"):
        view = move_views[name]
        changed = [chess.square_name(i) for i,(left,right) in enumerate(zip(before,view)) if left!=right]
        indistinguishable = sorted(other for other,value in move_views.items() if other!=name and value==view)
        result[name] = dict(blackView=view, changedSquares=changed, otherWhiteMovesWithSameBlackView=indistinguishable,
                            rookDestinationVisible=view[chess.parse_square(name[2:4])] != "?")
    result["armsLookIdenticalToBlack"] = move_views["d7d8"] == move_views["g6g1"]
    return result


if __name__ == "__main__":
    rows = [analyze(x) for x in json.loads(Path(sys.argv[1]).read_text())["boards"]]
    print(json.dumps([x for x in rows if x is not None],indent=2))
