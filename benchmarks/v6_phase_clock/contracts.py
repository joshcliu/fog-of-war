"""Compare ordered private endpoints across a preemption and two actual actions."""
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_phase_clock.player import BeliefClock, allowance


def history(side):
    board = referee.FowBoard()
    moves = "d2d4 d7d5 c1f4 g8f6 e2e3 e7e6 f1d3 b8d7 g1f3 c7c5 c2c3 f8e7 e1g1 e8g8 b1d2 b7b6".split()
    actual = "-"
    frames = []
    for move in moves:
        frames.append(referee.observation(board,side))
        if board.turn == side:
            yield actual,frames,{m.uci() for m in referee.fow_moves(board)}
            actual = move
            frames = []
        board.push(board.parse_uci(move))


def args_for(binary, engine):
    return SimpleNamespace(brain=str(binary),engine=str(engine),seed=1948611900,rounds=2)


def check_parity(binary, frozen, engine):
    results = {}
    fields = ("choice","positions","strategy","iterations","expansions","rootWorlds")
    for side in (True,False):
        left = Worker(args_for(frozen,engine),"candidate","w" if side else "b")
        right = Worker(args_for(binary,engine),"candidate","w" if side else "b")
        try:
            counts = []
            for seq,(actual,frames,legal) in enumerate(history(side),1):
                if seq > 4:
                    break
                end = time.monotonic()+75
                packet = wire(seq,actual,"-",180,end,frames)
                for w in (left,right):
                    w.send(packet)
                x,y = left.read(end),right.read(end)
                assert x["choice"] in legal and all(x[k]==y[k] for k in fields),(side,seq,x,y)
                counts.append(x["positions"])
            results["white" if side else "black"] = counts
        finally:
            left.close()
            right.close()
    return results


def run(binary, frozen, engine):
    with patch.dict(os.environ,{"FOW_PHASE_BELIEF":"0","FOW_PHASE_OPENING":"0","FOW_PHASE_DIGEST":"0"}):
        parity = check_parity(binary,frozen,engine)
    assert [allowance(x) for x in (180,40,0)] == [4.,2.,0.]
    with patch.dict(os.environ,{"FOW_PHASE_BELIEF":"1","FOW_PHASE_OPENING":"1","FOW_PHASE_DIGEST":"1"}):
        control = BeliefClock(Worker(args_for(binary,engine),"candidate","b"))
        sliced = BeliefClock(Worker(args_for(binary,engine),"candidate","b"))
        try:
            evidence = []
            for seq,(actual,frames,legal) in enumerate(history(False),1):
                end = time.monotonic()+120
                packet = wire(seq,actual,"-",180,end,frames)
                full = control.turn(seq,packet,end,90.)
                assert full["decisionSource"]=="search" and full["choice"] in legal
                # Turn six is a private position large enough to preempt its update.
                limit = .0001 if seq==6 else 90.
                row = sliced.turn(seq,packet,end,limit)
                if seq==6:
                    assert row["decisionSource"]=="beliefPending" and sliced.busy==6 and sliced.phase=="belief",row
                    continue
                assert row["decisionSource"]=="search" and row["choice"] in legal
                assert control.ready==sliced.ready and row["refinementCeiling"]==full["refinementCeiling"]
                if seq==7:
                    assert row["resumed"] and row["discardedStale"]==1 and sliced.latest==7
                    evidence.append(dict(current=seq,actual=actual,positions=row["positions"],digest=sliced.ready["digest"]))
                    break
            assert evidence
        finally:
            control.worker.close()
            sliced.worker.close()
        ceilings = []
        for seq,bank,expected in ((1,180,4.),(11,180,2.5),(21,180,1.),(30,180,1.),(1,20,1.),(1,40,2.5)):
            worker = Worker(args_for(binary,engine),"candidate","w")
            try:
                end = time.monotonic()+30
                frames = [referee.observation(referee.FowBoard(),True)]
                packet = wire(seq,"-","-",bank,end,frames)
                row = BeliefClock(worker).turn(seq,packet,end,4.)
                assert row["refinementCeiling"]==expected and row["decisionSource"]=="search"
                ceilings.append([seq,bank,expected])
            finally:
                worker.close()
    return dict(fixedWorkParity=parity,resumedEndpoint=evidence,ceilings=ceilings)
