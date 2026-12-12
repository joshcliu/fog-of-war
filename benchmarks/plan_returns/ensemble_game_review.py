"""Audit outcome pairs and explain where independent native searches agree or fail."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import observation
from benchmarks.compute_slot import compute_slot
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha

JOB="sketch5-native-ensemble-returns-2026-11-16-v1"
VALUES=(0,1,3,3,5,9,0)


def material(board,side):
    return sum(VALUES[p.piece_type]*(1 if p.color==side else -1) for p in board.piece_map().values())


def main():
    root=ROOT/"results"/JOB;plan=read(root/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(JOB+".json"))
    assert read(ROOT/"results/remote-jobs"/JOB/"state.json")["exitCode"]==0
    complete=read(root/"review.json")
    pins=read(root/"pins.json")
    for name,digest in {**plan["hashes"],**plan["remoteHashes"]}.items():
        assert pins[name]==digest
        if (ROOT/name).is_file():
            assert sha(ROOT/name)==digest,name
    case_rows={}
    counts=Counter();terminal=Counter()
    for key,c in plan["cases"].items():
        b,_,_,private=position(plan,c)
        side=b.turn
        proposals=[]
        for a in c["actions"]:
            m=chess.Move.from_uci(a)
            proposals.append(dict(move=a,piece=b.piece_at(m.from_square).symbol(),target=private[c["side"]]["observations"][-1][m.to_square]))
        case_rows[int(key)]=dict(id=c["id"],ply=c["ply"],side=c["side"],material=material(b,side),actions=proposals,branches=[])
    for job in plan["jobs"]:
        folder=root/f"branch-{job['index']:04d}"
        counts.update(wire_check(plan,root,job))
        result=read(folder/"result.json")
        c=plan["cases"][str(job["parent"])]
        b,*_=position(plan,c)
        side=b.turn;steps=[json.loads(s) for s in (folder/"moves.jsonl").open()]
        first=[];loser_view=None;swing=None
        start=material(b,side)
        for i,step in enumerate(steps):
            if i<4:first.append(step["move"])
            if i==len(steps)-1:loser_view=observation(b,b.turn)
            b.push_uci(step["move"])
            if i==9:swing=material(b,side)-start
        pts={"1-0":float(side),"0-1":float(not side),"1/2-1/2":.5}[result["result"]]
        attackers=[]
        if result["reason"]=="King capturable":
            for sq in b.attackers(b.turn,b.king(not b.turn)):
                attackers.append(dict(piece=b.piece_at(sq).symbol(),square=chess.square_name(sq),hidden=loser_view[sq]=="?"))
            assert attackers
        terminal[result["reason"]]+=1
        case_rows[job["parent"]]["branches"].append(dict(action=job["action"],defender=job["opponent"],repeat=job["repeat"],
            index=job["index"],points=pts,plies=len(steps),firstMoves=first,attackers=attackers,swingAtTen=swing,
            chosenSeatRestoreWorlds=result["receipt"][c["side"]]["worlds"],lastMove=steps[-1]["move"]))
    stats=Counter();by_opponent=defaultdict(Counter)
    for c in case_rows.values():
        margins=[]
        for op in plan["opponents"]:
            branches=[g for g in c["branches"] if g["defender"]==op]
            assert len(branches)==4
            scores=[[next(g["points"] for g in branches if g["action"]==a and g["repeat"]==r) for a in (0,1)] for r in (0,1)]
            delta=sum(b-a for a,b in scores);margins.append(delta)
            by_opponent[op]["single"]+=sum(a for a,b in scores)
            by_opponent[op]["combined"]+=sum(b for a,b in scores)
            by_opponent[op]["betterOpenings"]+=int(delta>0)
            by_opponent[op]["worseOpenings"]+=int(delta<0)
            by_opponent[op]["tiedOpenings"]+=int(delta==0)
        c["margins"]=dict(zip(plan["opponents"],margins))
        stats["strictlyBetterBoth"]+=int(min(margins)>0)
        stats["strictlyWorseBoth"]+=int(max(margins)<0)
        stats["oppositeDirection"]+=int(min(margins)<0<max(margins))
    for op,table in by_opponent.items():
        assert (table["single"],table["combined"])==(complete["points"][op]["reference"],complete["points"][op]["ensemble"])
    assert dict(counts)==complete["sources"] and sum(terminal.values())==216
    out=ROOT/"results/local-native-ensemble-game-review-2026-11-16-v1"
    out.mkdir(exist_ok=False)
    save(out/"origins.json",list(case_rows.values()))
    save(out/"review.json",dict(origins=len(case_rows),completed=216,cleanExits=432,plies=sum(counts.values()),bySource=counts,
           reasons=terminal,byOpponent=by_opponent,acrossDefenders=stats,pins=sha(root/"pins.json"),originsHash=sha(out/"origins.json")))
    print(dict(stats),dict(by_opponent),flush=True)


if __name__=="__main__":
    with compute_slot("independent paired native search continuation review"):
        main()
