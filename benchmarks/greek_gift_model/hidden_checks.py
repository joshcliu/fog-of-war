"""Retrospective referee audit of immediate threats against either seat in v29 games."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, compute_slot, read, save
from referee import FowBoard, fow_moves, observation
import chess


def audit(replay):
    frames = replay["frames"]
    board = FowBoard()
    for index, (before, after) in enumerate(zip(frames, frames[1:]), 1):
        move = board.parse_uci(after["move"])
        board.push(move)
        if index == len(frames) - 1:
            break
        defender = board.turn
        king = board.king(defender)
        if king is None or not board.is_attacked_by(not defender, king):
            continue
        side = "white" if defender else "black"
        assert observation(board, defender) == after[side]
        moves = fow_moves(board)
        unsafe = set()
        for reply in moves:
            board.push(reply)
            if board.is_attacked_by(board.turn, board.king(defender)):
                unsafe.add(reply.uci())
            board.pop()
        actual = frames[index + 1]["move"]
        assert any(m.uci() == actual for m in moves)
        exposed = actual in unsafe
        if exposed:
            assert index + 1 == len(frames) - 1 and replay["reason"] == "King capturable"
        yield dict(id=replay["id"], ply=index, defender=replay[side], side=side,
                   viewUnchanged=before[side] == after[side], reply=actual,
                   legal=len(moves), surviving=len(moves)-len(unsafe), lost=exposed)


def main():
    games = [g for g in read(DATA/"selection.json") if g["id"] != "tj90viu8"
             and g[("white" if g["white"] == "Greek Gift" else "black")+"Version"] == 29]
    cohort = sorted(games, key=lambda g: sha256(g["id"].encode()).digest())[:64]
    events = []
    for g in cohort:
        replay = read(DATA/"replays"/(g["id"]+".json"))
        assert all(replay[k] == g[k] for k in ("id","white","black","whiteVersion","blackVersion","reason","result"))
        events.extend(audit(replay))
    groups = defaultdict(Counter)
    for event in events:
        seat = "Greek Gift" if event["defender"] == "Greek Gift" else "other team"
        key = seat + (", identical view" if event["viewUnchanged"] else ", changed view")
        group = groups[key]
        group["total"] += 1
        if event["surviving"]:
            group["escapable"] += 1
            group["missedEscape"] += int(event["lost"])
        else:
            group["forced"] += 1
    result = dict(description="Exploratory training-version sample. First 64 game IDs by SHA-256 after excluding the Farsight example. Count only actual king threats followed by a played defender move. Compare the defender's own board strings before and after the threat. Referee truth is used solely for retrospective scoring. Events within a game are dependent.",
                  roster=[g["id"] for g in cohort], events=events, grouped=groups)
    save(OUT/"v29-hidden-checks.json",result)
    print(dict(groups))


if __name__ == "__main__":
    with compute_slot("Inspect king threats and private observations in 64 Greek Gift v29 replays"):
        main()
