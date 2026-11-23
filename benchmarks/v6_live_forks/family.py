"""A referee-owned position and two private seats. Only each seat's view crosses its wire."""
import copy
from contextlib import ExitStack
import json
from pathlib import Path
import random
import subprocess
import sys
import time
from types import SimpleNamespace

from benchmarks.overflow_fork.family import COLORS, Game, log_game, referee
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import Seat, make_controller

CONTROL=make_controller(Path(player.__file__).read_text())


def end(g):
    outcome=referee.outcome(g.board,g.repetitions)
    if outcome:return dict(result=outcome[0],reason=outcome[1],failedSide=None)
    if len(g.trace)>=800:raise RuntimeError("referee horizon")


def decide(g,seats):
    side=g.seat
    for i in (0,1):
        g.pending[i].append(referee.observation(g.board,i==0))
    bank=g.clocks[side];views=g.pending[side]
    g.wire_input[side].extend([*views,str(bank)])
    g.pending[side]=[]
    start=time.monotonic()
    try:row=seats[side].move(views,bank)
    except RuntimeError as e:
        if str(e) not in ("native worker exited","standby unavailable before bank","plain bot returned no move"):
            raise
        return None,g.forfeit(str(e))
    g.clocks[side]-=time.monotonic()-start
    if g.clocks[side]<0:
        g.clocks[side]=0.;return None,g.forfeit("Time forfeit")
    return row,None


def commit(g,row,move=None):
    return g.accept("MOVE "+json.dumps(dict(row,move=move or row["move"])))


def play(g,seats,limit=800):
    while True:
        result=end(g)
        if result:return result
        if len(g.trace)>=limit:return None
        row,failure=decide(g,seats)
        if failure:return failure
        if failure:=commit(g,row):return failure


def clone(seats,scope,side=None,move=None):
    copies=[];signatures=[]
    for i,s in enumerate(seats):
        peer,sign=s.snapshot(move if i==side else None)
        scope.callback(peer.close);copies.append(peer);signatures.append(sign)
    return copies,signatures


def qualify_release(p,g,seats):
    for i in (0,1):
        s=seats[i];cmd=[sys.executable,player.__file__,"--brain",p["originalBrain"],"--role",s.args.role,
                         "--engine",p["stockfish"],"--seed",str(s.args.seed),"--rounds",str(s.args.rounds)]
        if s.args.role=="plain":
            cmd=[p["v5Binary"],"--mode","reference","--paper-v2","--worlds","256","--capacity","4000000",
                 "--overflow-sample","262144","--serial","--rounds",str(s.args.rounds),"--engine",p["stockfish"],
                 "--seed",str(s.args.seed)]
        stream="\n".join(["fow",s.side+" 180 2",*g.wire_input[i]])+"\n"
        proc=subprocess.run(cmd,input=stream,text=True,capture_output=True,timeout=180,check=True)
        assert proc.stdout.splitlines()==["ready",*["move "+r["move"] for r in g.trace[i::2]]],proc.stderr[-400:]


def run(p,spec,dest):
    focal=spec["side"]
    calibration=spec["stage"]=="calibration"
    with ExitStack() as scope:
        seats=[]
        for i in (0,1):
            args=SimpleNamespace(brain=str(Path(p["output"])/"brain"),role="candidate" if i==focal else spec["opponent"],
                                 seed=spec["seed"]+i*1000000,engine=p["stockfish"],rounds=4 if calibration else 0,
                                 laboratory=False,metrics=None)
            s=Seat(CONTROL,args,("w","b")[i]);scope.callback(s.close);seats.append(s)
        g=Game()
        early=play(g,seats,spec["ply"])
        log_game(dest,"prefix",g,early or {"reason":"enrollment boundary","result":"*"})
        if early or any(s.context is None for s in seats):
            if calibration:raise RuntimeError("no calibration fork")
            return dict(ok=True,enrolled=False,spec=spec,early=early,reason="terminal" if early else "busy supervisor")
        assert g.seat==focal
        if calibration:qualify_release(p,g,seats)
        with ExitStack() as standard_scope:
            standard,receipts=clone(seats,standard_scope)
            (dest/"prefix-receipts.json").write_text(json.dumps(dict(clocks=g.clocks,seats=receipts)))
            standard_game=copy.deepcopy(g)
            if calibration:
                for variant,game,actors in (("original",g,seats),("clone",standard_game,standard)):
                    outcome=play(game,actors,spec["ply"]+4)
                    log_game(dest,variant,game,outcome or {"result":"*","reason":"fixture"})
                for a,b in zip(g.trace,standard_game.trace,strict=True):
                    for k in ("move","positions","iterations","rootWorlds","carriedWorlds","decisionSource","empty"):
                        assert a.get(k)==b.get(k),(k,a.get(k),b.get(k))
                return dict(ok=True,enrolled=True,spec=spec,plies=len(g.trace))
            # Play the ordinary branch with all costs on its own copied clock.
            normal=play(standard_game,standard)
            log_game(dest,"ordinary",standard_game,normal)
        seats[focal].extend()
        row,failure=decide(g,seats)
        if failure:
            log_game(dest,"extended",g,failure)
            return dict(ok=True,enrolled=True,spec=spec,ordinary=normal,extended=failure,teacher=failure,changed=False,status="worker failure")
        native=row["move"];teacher=row.get("teacherChoice",native)
        assert teacher==native or row.get("teacherStatus")=="complete"
        (dest/"choice.json").write_text(json.dumps(dict(row=row,clocks=g.clocks,ply=spec["ply"])))
        if teacher==native:
            final=commit(g,row) or play(g,seats)
            log_game(dest,"extended",g,final)
            return dict(ok=True,enrolled=True,spec=spec,ordinary=normal,extended=final,teacher=final,changed=False,
                        coverage=row.get("teacherCovered",0.),status=row.get("teacherStatus",row["decisionSource"]))
        if any(s.context is None for s in seats):raise RuntimeError("changed choice at non-quiescent fork")
        # Selection is complete. The two arms inherit the very same search, its
        # elapsed charge, and opponent state. Only the actual own move differs.
        with ExitStack() as paired_scope:
            other,post_receipts=clone(seats,paired_scope,focal,teacher)
            (dest/"post-receipts.json").write_text(json.dumps(dict(clocks=g.clocks,seats=post_receipts)))
            b=copy.deepcopy(g)
            branches=[("extended",g,seats,native),("teacher",b,other,teacher)]
            random.Random(spec["seed"]).shuffle(branches)
            results={}
            for name,game,actors,choice in branches:
                final=commit(game,row,choice) or play(game,actors)
                log_game(dest,name,game,final);results[name]=final
            return dict(ok=True,enrolled=True,spec=spec,ordinary=normal,changed=True,coverage=row["teacherCovered"],
                        status=row["teacherStatus"],**results)
