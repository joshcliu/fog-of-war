"""Postgame audit of immediate king exposure on later public opening decisions."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.private_openings.study import decisions
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
import chess
from referee import FowBoard, fow_moves, observation


def exposed(board, move):
    side = board.turn
    board.push(chess.Move.from_uci(move))
    try:
        return board.is_attacked_by(not side,board.king(side))
    finally:
        board.pop()


def main():
    directory=ROOT/"results/local-private-opening-policy-2026-11-14-v2"
    table=read(directory/"opening-table.json")
    split=read(directory/"split.json")
    plan=read(ROOT/"benchmarks/plans/local-private-opening-policy-2026-11-14-v2.json")
    files={r["id"]:r for r in read(ROOT/plan["manifest"])["games"]}
    n=Counter()
    examples=[]
    for game in split["test"]:
        entry=files[game]
        path=ROOT/entry["path"]
        assert sha(path)==entry["sha256"]
        frames=read(path)["frames"]
        histories={p:(side,key,legal,move) for side in ("white","black")
                   for p,key,legal,move,_,_ in decisions(frames,side)}
        board=FowBoard()
        for ply,(side,key,legal,actual) in sorted(histories.items()):
            assert observation(board,board.turn)==frames[ply][side]
            if key in table:
                proposed=table[key]["move"]
                assert proposed in legal and chess.Move.from_uci(proposed) in fow_moves(board)
                danger=exposed(board,proposed)
                baseline=exposed(board,actual)
                n["covered"]+=1
                n["changes"]+=int(proposed!=actual)
                n["dangerActual"]+=int(baseline)
                n["dangerBook"]+=int(danger)
                n["newExposures"]+=int(danger and not baseline)
                n["avoidedExposures"]+=int(baseline and not danger)
                if danger or baseline:
                    examples.append(dict(game=game,ply=ply,actual=actual,proposed=proposed,bookDanger=danger,actualDanger=baseline))
            board.push_uci(actual)
    report=dict(games=len(split["test"]),counts=n,examples=examples,
                limitation="Fixed full table on authentic held-out positions. After a hypothetical deviation the subsequent logged game is a separate position test. Only immediate capture of our king is checked.")
    save(directory/"king-exposure.json",report)
    print(dict(n))


if __name__=="__main__":
    with compute_slot("held-out opening immediate king exposure"):
        main()
