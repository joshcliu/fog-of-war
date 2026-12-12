"""Audit the decision that ended each game, including what the losing player saw."""
from collections import Counter
import gzip
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.v6_risk_reconciliation.study import capturable,read
from benchmarks.v6_belief_parallel.playing import audit_replay

VALUES=(0,1,3,3,5,9,0)


def material(board, side):
    return sum(VALUES[p.piece_type]*(1 if p.color==side else -1) for p in board.piece_map().values())


def audit(path, stage, arm):
    results=[]
    for directory in sorted((path/stage).glob(f"{arm}-*")):
        spec=read(directory/"spec.json")
        with gzip.open(directory/"replay.json.gz","rt") as f:game=json.load(f)
        audit_replay(game,[180,2])
        if game.get("failedSide"):
            results.append(dict(id=spec["id"],reason=game["reason"],forfeit=game["failedSide"]))
            continue
        record=dict(id=spec["id"],reason=game["reason"],result=game["result"])
        results.append(record)
        if game["reason"]!="King capturable":continue
        frames=game["frames"]
        board=referee.FowBoard();counts=Counter([referee.position_key(board)])
        for frame in frames[1:-1]:
            board.push(board.parse_uci(frame["move"]));counts[referee.position_key(board)]+=1
        defender=board.turn
        side="white" if defender else "black"
        actual=board.parse_uci(frames[-1]["move"])
        assert capturable(board,counts,actual)
        escapes=[m.uci() for m in referee.fow_moves(board) if not capturable(board,counts,m)]
        view=referee.observation(board,defender)
        record.update(losingSeat=side,focalLost=side==spec["color"],ply=frames[-2]["ply"],chosen=actual.uci(),
                      materialBefore=material(board,defender),bank=frames[-2]["clocks"][int(not defender)],
                      legal=len(referee.fow_moves(board)),safe=escapes,privateView=view)
        board.push(actual)
        sources=sorted(board.attackers(not defender,board.king(defender)))
        record["attackers"]=[dict(square=chess.square_name(sq),piece=board.piece_at(sq).symbol(),
                                  visibleBefore=view[sq]!="?") for sq in sources]
        assert sources
        trace=directory/(side+".jsonl.gz")
        if trace.exists():
            with gzip.open(trace,"rt") as f:traces=[x for x in map(json.loads,f) if x["decision"]==record["ply"]//2+1]
            if traces:
                row=traces[0]; assert row["move"]==actual.uci()
                record["decisionSource"]=row["decisionSource"]
                record["positions"]=row.get("positions")
                record["policyMass"]=row.get("strategy",{}).get(actual.uci())
    endings=[r for r in results if "safe" in r]
    panels={}
    for name,rr in (("bothSeats",endings),("focalLosses",[r for r in endings if r["focalLost"]])):
        free=[r for r in rr if r["safe"]]
        panels[name]=dict(kingLosses=len(rr),withImmediateEscape=len(free),
                          escapeWhileMaterialEvenOrAhead=sum(r["materialBefore"]>=0 for r in free),
                          escapeWhileAllAttackersHidden=sum(all(not e["visibleBefore"] for e in r["attackers"]) for r in free),
                          escapeOnSearch=sum(r.get("decisionSource")=="search" for r in free),
                          escapeWithNativeChosenMassOne=sum((r.get("policyMass") or 0)>.999999 for r in free),
                          medianMaterialWhenEscape=statistics.median(r["materialBefore"] for r in free) if free else None)
    return dict(source=str(path),stage=stage,arm=arm,games=len(results),panels=panels,gamesReviewed=results)


if __name__=="__main__":
    src,stage,arm,dest=sys.argv[1:]
    result=audit(Path(src),stage,arm)
    with Path(dest).open("x") as f:json.dump(result,f,indent=2);f.write("\n")
    print(json.dumps(result["panels"]))
