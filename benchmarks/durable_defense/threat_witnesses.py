"""Locate the decision-stage failure in actual avoidable terminal king attacks."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.durable_defense.register import COHORTS
from benchmarks.submission_composition.study import read, save


def attackers(board, move):
    side=board.turn
    board.push(move)
    k=board.king(side)
    hits={(chess.square_name(s),board.piece_at(s).symbol()) for s in board.attackers(not side,k)} if k is not None else set()
    board.pop()
    return hits


def main():
    out=ROOT/"results/local-durable-defense-witnesses-2026-11-15-v1"
    out.mkdir(exist_ok=False)
    paths=[ROOT/"results"/c/"protocol.json" for c in COHORTS]
    save(out/"design.json",dict(sources={str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in paths},
         method="Evaluate every frozen player's final losing move ending in a capturable king on the three population rosters. Deduplicate exact trajectories within bot color. Check whether any legal alternative survives the immediately following enemy capture. Compare actual attacker type and square after the played move with archived private search roots, broader native guard exposure counts and whether a value-comparable safer action existed. Referee descriptions are retrospective."))
    seen=set()
    counts=Counter()
    examples=[]
    for roster in map(read,paths):
        for spec in roster["games"]:
            if spec["stage"]!="population":continue
            d=ROOT/roster["output"]/spec["id"]/"game"
            replay=read(d/"replay.json")
            side=spec["color"]=="white"
            frames=replay["frames"]
            trajectory=(side,tuple(f["move"] for f in frames[1:]))
            if trajectory in seen:continue
            seen.add(trajectory)
            counts["games"]+=1
            if replay["result"]!=("0-1" if side else "1-0"):continue
            counts["losses"]+=1
            if replay["reason"]!="King capturable":continue
            counts["kingLosses"]+=1
            ply=len(frames)-2
            if (ply%2==0)!=side:
                counts["opponentLastMove"]+=1
                continue
            board=FowBoard()
            for f in frames[1:ply+1]:board.push_uci(f["move"])
            rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
            r=rows[ply]
            action=chess.Move.from_uci(r["move"])
            assert action.uci()==frames[-1]["move"] and observation(board,side)==frames[ply][spec["color"]]
            actual=attackers(board,action)
            safe=[m.uci() for m in fow_moves(board) if not attackers(board,m)]
            assert actual
            if not safe:
                counts["alreadyForced"]+=1
                continue
            counts["atLeastOneImmediateEscape"]+=1
            broad=r.get("kingGuard") or {}
            guard=broad.get("counts",{}).get(r["move"])
            fenlist=r.get("roots") or []
            any_threat=exact=0
            for fen in fenlist:
                world=FowBoard(fen)
                assert action in fow_moves(world) and observation(world,side)==frames[ply][spec["color"]]
                represented=attackers(world,action)
                any_threat+=bool(represented)
                exact+=bool(represented & actual)
            counts["positiveBelief"]+=bool(r.get("currentWorlds"))
            counts["positiveGuard"]+=bool(guard and guard[1]>0)
            counts["hasRoots"]+=bool(fenlist)
            counts["anyModeledExposure"]+=bool(any_threat)
            counts["exactAttackerInSearch"]+=bool(exact)
            values={m:v for m,v in (broad.get("values") or {}).items() if isinstance(v,(int,float))}
            alternatives=[]
            if guard and values:
                for m in safe:
                    count=broad["counts"].get(m)
                    if count and count[0]==guard[0] and count[1]<guard[1] and values.get(m,-1e9)>=max(values.values())-.2:
                        alternatives.append(m)
            counts["saferValueComparableActualEscape"]+=bool(alternatives)
            examples.append(dict(folder=str(d.relative_to(ROOT)),side=spec["color"],ply=ply,move=r["move"],actual=sorted(actual),
                                 worlds=r.get("currentWorlds"),rootCount=len(fenlist),rootsShowingExposure=any_threat,
                                 rootsShowingActualAttacker=exact,guard=guard,immediateEscapes=safe,saferWithinBand=alternatives))
    save(out/"audit.json",dict(counts=dict(counts),losses=examples))
    print(dict(counts))


if __name__=="__main__":
    with compute_slot("audit final king attacks against logged search worlds"):
        main()
