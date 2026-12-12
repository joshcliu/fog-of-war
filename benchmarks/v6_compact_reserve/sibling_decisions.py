"""Check a running player's recovered belief and move on two development histories."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import shutil
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.compute_slot import compute_slot
from benchmarks.overflow_fork.family import referee
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_compact_reserve.endpoint_audit import ROOT, save
from benchmarks.v6_compact_reserve.sibling_study import digest


def play(inputs, case, plan, mode):
    args = SimpleNamespace(brain=str(ROOT/plan["brain"]),engine=str(ROOT/plan["stockfish"]),
                           seed=case["nativeSeed"],rounds=0)
    with patch.dict(os.environ,{"FOGITOS_PACKED_RESERVE":"1","FOGITOS_RESERVE_SIBLINGS":str(int(mode=="siblings"))}):
        actor=Worker(args,"candidate",case["side"][0])
    replies=[]
    try:
        for index,row in enumerate(inputs,1):
            focal=index>=case["decision"]
            actual=inputs[index-2]["own"] if index>case["decision"] else "-"
            bank=row["bank"]
            end=time.monotonic()+(bank-min(2.,bank*.25) if focal else 90.)
            actor.send(wire(index,actual,"-" if focal else row["own"],bank,end,row["views"]))
            answer=actor.read(end+1.)
            if not answer or answer["seq"]!=index:raise RuntimeError("private worker failed to publish")
            if not focal:
                if answer["choice"]!=row["own"]:raise RuntimeError("private prefix drift")
                continue
            replies.append({k:answer.get(k) for k in ("seq","choice","strategy","rootWorlds","positions","empty",
                                "reserveAttempts","reserveSuccesses","lastReserveBoards","lastReserveSiblings",
                                "beliefSeconds","searchSeconds","iterations")})
    finally:
        actor.close()
    return replies


def run(path):
    plan=json.loads(path.read_text())
    for target,pin in plan["pins"].items():
        if digest(ROOT/target)!=pin:raise ValueError(target)
    out=ROOT/plan["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    try:
        for case in plan["cases"]:
            src=(ROOT/case["receipt"]).parent
            with gzip.open(src/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
            seat=int(case["side"]=="black")
            pending=[]; turns=[]
            for ply,frame in enumerate(frames[:-1]):
                pending.append(frame[case["side"]])
                if ply%2!=seat:continue
                turns.append(dict(views=pending,bank=frame["clocks"][seat],own=frames[ply+1]["move"]))
                pending=[]
                if len(turns)==case["decision"]+1:break
            assert len(turns)==case["decision"]+1
            for mode in case["order"]:
                rs=play(turns,case,plan,mode)
                save(out/(case["id"]+"-"+mode+".json"),rs)
        summaries=[]
        for case in plan["cases"]:
            with gzip.open((ROOT/case["receipt"]).parent/"replay.json.gz","rt") as f:frames=json.load(f)["frames"]
            records={mode:json.loads((out/(case["id"]+"-"+mode+".json")).read_text()) for mode in case["order"]}
            for offset in range(2):
                ply=2*(case["decision"]+offset-1)+int(case["side"]=="black")
                board=referee.FowBoard()
                repetitions=Counter({referee.position_key(board):1})
                for frame in frames[1:ply+1]:
                    board.push(board.parse_uci(frame["move"]))
                    repetitions[referee.position_key(board)]+=1
                arms={}
                for mode,values in records.items():
                    row=values[offset]
                    choice=row["choice"]; outcome=None
                    if choice!="-":
                        nextboard=board.copy()
                        m=nextboard.parse_uci(choice)
                        assert m in referee.fow_moves(nextboard)
                        nextboard.push(m)
                        history=repetitions.copy()
                        history[referee.position_key(nextboard)]+=1
                        outcome=referee.outcome(nextboard,history)
                    arms[mode]=dict(move=choice,boards=row["positions"],roots=row["rootWorlds"],restored=row["reserveSuccesses"],
                                   additions=row["lastReserveSiblings"],immediateOutcome=outcome)
                summaries.append(dict(case=case["id"],decision=case["decision"]+offset,
                                      actualMove=frames[ply+1]["move"],arms=arms))
        save(out/"summary.json",dict(decisions=summaries,scope="Development replay. Fixed-work historical prefix, timed focal search. Only archived own moves advance the private history. A dash means the main worker declined; the emergency worker is outside this diagnostic."))
    except BaseException as error:
        save(out/"failure.json",dict(error=repr(error)))
        raise


if __name__=="__main__":
    with compute_slot("Timing v6 decisions after two different private recoveries"):
        run(Path(sys.argv[1]))
