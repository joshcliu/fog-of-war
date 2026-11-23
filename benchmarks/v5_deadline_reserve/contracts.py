"""Force an interrupted native turn, resume it and verify the action that was committed."""
import json
from pathlib import Path
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.v5_deadline_reserve.player import Worker,wire
from types import SimpleNamespace


def run(binary,engine):
    args=SimpleNamespace(brain=str(binary),engine=str(engine),seed=1798599000,rounds=4)
    w=Worker(args,'candidate','w')
    board=referee.FowBoard()
    v=referee.observation(board,True)
    try:
        w.send(wire(1,'-','-',180,time.monotonic()-1,[v]))
        w.pause();w.resume()
        stale=w.read(time.monotonic()+15)
        assert stale['seq']==1 and stale['choice']=='-'
        actual='a2a3';board.push(board.parse_uci(actual));v1=referee.observation(board,True)
        board.push(board.parse_uci('d7d5'));v2=referee.observation(board,True)
        w.send(wire(2,actual,'-',180,time.monotonic()+20,[v1,v2]))
        row=w.read(time.monotonic()+20)
        assert row['seq']==2 and row['positions'] and row['choice'] in [m.uci() for m in referee.fow_moves(board)]
        return dict(stale=stale['choice'],actual=actual,resumedMove=row['choice'],positions=row['positions'])
    finally:w.close()
