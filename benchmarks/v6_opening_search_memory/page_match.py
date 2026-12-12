"""Test the prepared continuation after cloning both ordinary live seats."""
from contextlib import ExitStack
import copy
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_forced_pairs.family import lab
from benchmarks.v6_live_forks import family as live


def index_pages(source,dest):
    rows=list(map(json.loads,(source/"pages.jsonl").read_text().splitlines()))
    with (dest/"lookup.txt").open("x") as f:
        for i,row in enumerate(rows):
            name=Path(row["file"]).name
            assert name==f"reply-{i}.tree"
            shutil.copyfile(source/name,dest/name)
            print(row["move"],row["ownView"],row["view"],name,file=f)
    return rows


def qualify(out,rows,p):
    board=live.referee.FowBoard()
    initial=live.referee.observation(board,True)
    opener=rows[0]["move"]
    board.push_uci(opener)
    own=live.referee.observation(board,True)
    by_view={}
    for m in live.referee.fow_moves(board):
        b=board.copy();b.push(m)
        by_view.setdefault(live.referee.observation(b,True),[]).append(b)
    assert set(by_view)=={r["view"] for r in rows}
    checks=[]
    for i,r in enumerate(rows):
        examples=by_view[r["view"]][:2]
        for j,example in enumerate(examples):
            seed=p["checkSeed"]+10*i+j
            def run(brain, armed):
                env=dict(os.environ,FOW_OPENING_CONTROL_MOVE=opener)
                data=(f"LABPAGE {out}\n".encode() if armed else b"")
                end=time.monotonic()+15
                data+=player.wire(1,"-","-",15,end,[initial])
                data+=player.wire(2,opener,"-",15,end,[own,r["view"]])
                proc=subprocess.run([brain,"candidate","w",str(seed),p["stockfish"],"4"],
                                    input=data,capture_output=True,timeout=30,check=True,env=env)
                ready,*lines=proc.stdout.splitlines()
                assert ready==b"READY"
                if armed: assert json.loads(lines.pop(0))=={"armed":True}
                return list(map(json.loads,lines))
            candidate=run(out/"brain",True)
            off=run(out/"brain",False)
            orig=run(Path(p["parent"])/"brain",False)
            keys=["choice","positions","rootWorlds","carriedWorlds","expansions","iterations","pmax"]
            assert [[x[k] for x in off] for k in keys]==[[x[k] for x in orig] for k in keys]
            assert all(x[0]["choice"]==opener for x in (candidate,off,orig))
            c=candidate[1]
            assert c["choice"] in {m.uci() for m in live.referee.fow_moves(example)}
            accepted="replyPageRejected" not in c
            if accepted: assert c["replyPageNodes"]==r["nodes"] and c["carriedWorlds"]==r["roots"]
            else: assert c["replyPageNodes"]==0 and c["replyPageRejected"]=="Search deadline"
            assert c["positions"]==len(by_view[r["view"]]) and "replyPageSeconds" not in off[1]
            checks.append(dict(case=i,privateView=r["view"],seed=seed,accepted=accepted,nodes=c["replyPageNodes"],
                               seconds=c["replyPageSeconds"],ordinary=off[1]["choice"],prepared=c["choice"]))
    return dict(passed=all(c["accepted"] and c["seconds"]<.5 for c in checks),
                checks=checks,allLegal=True,flagOffParity=True)


def pair(p,spec,dest,opener,*,smoke=False):
    out=Path(p["output"]).resolve()
    with ExitStack() as origin:
        seats=[]
        for i,side in enumerate(("w","b")):
            args=SimpleNamespace(brain=str(out/"brain"),role="candidate",seed=spec["seed"]+i*1000000,
                                 engine=p["stockfish"],rounds=4 if smoke else 0,laboratory=False,metrics=None)
            with patch.dict(os.environ, {"FOW_OPENING_CONTROL_MOVE":opener} if i==0 else {}):
                seat=live.Seat(live.CONTROL,args,side)
            origin.callback(seat.close);seats.append(seat)
        game=live.Game()
        assert live.play(game,seats,2) is None
        assert game.trace[0]["move"]==opener and game.seat==0
        arms=["ordinary","prepared"]
        random.Random(spec["seed"]).shuffle(arms)
        result={};receipts={};streams={};usage=None
        for arm in arms:
            with ExitStack() as s:
                actors,receipts[arm]=live.clone(seats,s)
                streams[arm]=[lab(w,f"LABSTREAM {spec['stream']+2*i+j}")["next"]
                              for i,actor in enumerate(actors) for j,w in enumerate(actor.workers)]
                if arm=="prepared":assert lab(actors[0].workers[0],"LABPAGE "+str(out))=={"armed":True}
                g=copy.deepcopy(game)
                limit=12 if smoke else 800
                end=live.play(g,actors,limit)
                if smoke and end is None:
                    end=dict(result="1/2-1/2",reason="Move limit reached",failedSide=None)
                audit_frames(dict(frames=g.frames,**end),limit)
                live.log_game(dest,arm,g,end)
                row=g.trace[2] if len(g.trace)>2 else {}
                result[arm]=dict(**end,plies=len(g.trace),nextMove=row.get("move"))
                if arm=="prepared":
                    usage={k:row.get(k) for k in ("replyPageSeconds","replyPageNodes","replyPageRejected",
                           "carriedWorlds","decisionSource","choice")}
        assert receipts["prepared"]==receipts["ordinary"] and streams["prepared"]==streams["ordinary"]
        return dict(ok=True,spec=spec,commonClocks=game.clocks,blackReply=game.trace[1]["move"],
                    firstMove=opener,outcomes=result,usage=usage,origin=receipts["ordinary"])
