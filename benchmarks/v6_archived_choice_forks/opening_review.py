"""Enumerate White's private opening histories up to the archived queen capture."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
import chess
import referee


def compatibles(views, own_actions):
    board = referee.FowBoard()
    assert referee.observation(board, chess.WHITE) == views[0]
    boards = {referee.position_key(board): board}
    for ply, view in enumerate(views[1:], 1):
        kept = {}
        for before in boards.values():
            moves = referee.fow_moves(before)
            if before.turn == chess.WHITE:
                moves = [move for move in moves if move.uci() == own_actions[(ply - 1) // 2]]
            for move in moves:
                after = before.copy(stack=False)
                after.push(move)
                if referee.observation(after, chess.WHITE) == view:
                    kept[referee.position_key(after)] = after
        boards = kept
    return list(boards.values())


def review(archive):
    with gzip.open(archive / "replay.json.gz", "rt") as stream:
        frames = json.load(stream)["frames"]
    with gzip.open(archive / "white.jsonl.gz", "rt") as stream:
        receipt = next(r for r in map(json.loads, stream) if r["decision"] == 7)
    prefix = frames[:13]
    boards = compatibles([f["white"] for f in prefix], [f["move"] for f in prefix[1::2]])
    assert len(boards) == receipt["positions"] == 21
    menus = [{move.uci() for move in referee.fow_moves(b)} for b in boards]
    assert all(menu == menus[0] for menu in menus)
    eligible = {}
    for action in sorted(menus[0]):
        attacks = Counter()
        exposed = 0
        for board in boards:
            child = board.copy(stack=False)
            child.push_uci(action)
            queens = child.pieces(chess.QUEEN, chess.WHITE)
            assert len(queens) == 1
            replies = [m for m in referee.fow_moves(child) if m.to_square in queens]
            exposed += bool(replies)
            attacks.update(m.uci() for m in replies)
        eligible[action] = {"queenCapturable": exposed, "replies": dict(attacks)}
    return dict(boards=len(boards), move=receipt["move"], strategy=receipt["strategy"],
                actualReply=frames[14]["move"], c6Visible=prefix[-1]["white"][chess.C6] != "?",
                alternatives=eligible)


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=2))
