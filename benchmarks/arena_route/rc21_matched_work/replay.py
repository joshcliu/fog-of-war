"""Recompute every hidden state, visibility mask and terminal verdict from the retained moves."""
from collections import Counter
from pathlib import Path
import json
import sys

from comparison import ARMS, COLORS
from grade import unzip

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "vendor/mit-starter"))
import referee


def replay(board, repetitions, frames):
    for frame in frames:
        if referee.outcome(board, repetitions):
            raise ValueError(("Move after terminal verdict", frame["ply"]))
        move = referee.chess.Move.from_uci(frame["move"])
        if move not in referee.fow_moves(board):
            raise ValueError(("Illegal archived move", frame["ply"], frame["move"]))
        board.push(move)
        repetitions[referee.position_key(board)] += 1
        if frame != referee.make_frame(board, frame["clocks"], frame["move"]):
            raise ValueError(("Recomputed board or private observations differ", frame["ply"]))


def verdict(board, repetitions):
    result = referee.outcome(board, repetitions)
    if result is None and len(board.move_stack) == 1000:
        return ("1/2-1/2", "Move limit reached")
    return result


def verify(directory):
    totals = Counter()
    rows = [json.loads(line) for line in (directory / "closed.jsonl").read_text().splitlines()]
    for row in rows:
        d=directory / "lab-build" / f"origin-{row['pair']:02d}-{row['color']}"
        result=json.loads((d / "result.json").read_text())
        prefix=unzip(d / "prefix.json.gz")["frames"]
        board=referee.FowBoard()
        reps=Counter({referee.position_key(board):1})
        if prefix[0] != referee.make_frame(board,[180.,180.]):
            raise ValueError("First private observations differ")
        replay(board,reps,prefix[1:])
        totals["origins"]+=1
        totals["prefixPlies"]+=len(prefix)-1
        if not result["disagreement"]:
            if verdict(board,reps) != tuple(result["terminal"]):
                raise ValueError(("Zero-change stock ending differs",d))
            continue
        if verdict(board,reps) is not None or int(not board.turn) != COLORS.index(row["color"]):
            raise ValueError(("Invalid live fork position",d))
        for repeat in result["repeats"]:
            for arm in ARMS:
                data=unzip(d / f"tail-{repeat['repeat']}-{arm}.json.gz")
                fork,counts=board.copy(),reps.copy()
                replay(fork,counts,data["frames"])
                end=data["ending"]
                if verdict(fork,counts) != (end["result"],end["reason"]):
                    raise ValueError(("Terminal verdict differs",d,repeat["repeat"],arm))
                totals["branches"]+=1
                totals["branchPlies"]+=len(data["frames"])
    return dict(**totals,allMovesLegal=True,bothPrivateViewsVerified=True,terminalVerdictsVerified=True)


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]))))
