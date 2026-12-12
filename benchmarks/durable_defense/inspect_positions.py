"""Audit first-ply effects on each original board after every private choice has been sealed."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, outcome, position_key, observation
from benchmarks.correction_returns.branch import position
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save


def inspect(plan, receipts):
    result=[]
    for case in plan["cases"].values():
        choices=read(receipts/f"choice-{case['index']:03d}.json")
        board, reps, _, private=position(plan,case)
        old={r["ply"]:r for r in map(json.loads,(ROOT/case["folder"]/"candidate.jsonl").read_text().splitlines())}[case["ply"]]
        equality=sum(position_key(FowBoard(fen))==position_key(board) for fen in old["roots"])
        outcomes=[]
        for action in case["actions"]:
            b=board.copy(stack=False)
            b.push_uci(action)
            counts=reps.copy()
            counts[position_key(b)]+=1
            end=outcome(b,counts)
            captures=[m.uci() for m in fow_moves(b) if m.to_square==b.king(not b.turn)]
            outcomes.append(dict(action=action,guard=old["kingGuard"]["counts"][action],
                                 nativeValue=old["kingGuard"]["values"][action],immediate=end,captures=captures))
        result.append(dict(case=case["index"],ply=case["ply"],side=case["side"],source=case["originGame"],folder=case["folder"],
                           actualInRoots=equality,rootCount=len(old["roots"]),currentWorlds=old["currentWorlds"],
                           tactical=choices["tactical"]["action"],ordinary=choices["ordinary"]["action"],
                           ownView=private[case["side"]]["observations"][-1],arms=outcomes))
    return result


if __name__=="__main__":
    with compute_slot("post-selection audit of actual boards and immediate king captures"):
        p,receipts,out=map(Path,sys.argv[1:])
        assert len(list(receipts.glob("choice-*.json")))==len(read(p)["cases"])
        assert not out.exists()
        save(out,inspect(read(p),receipts))
