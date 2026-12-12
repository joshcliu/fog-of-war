"""Select matched public decisions exclusively from the player's view and legal menu."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from uniform_random import ObservationTracker
from benchmarks.paper_clock.study import sha,save
from benchmarks.rc1_quiet_tactics.study import stable,opening,read_game,read

def private_cases(p):
    manifest=read(ROOT/p["manifest"]);assert manifest["bothTop20"]
    teams=[r["id"] for r in read(ROOT/p["ranking"])["players"][:5]]
    old=read(ROOT/p["exclude"]);exclude={r["opening"] for r in old if r["panel"]=="public"}
    used={r["id"] for r in old if r["panel"]=="public"}
    groups={(t,s):iter(sorted([r for r in manifest["games"] if r[s+"PlayerId"]==t],key=lambda r:stable(p["id"],t,s,r["id"]))) for t in teams for s in ("white","black")}
    result=[];receipts=[];values=dict(n=3,b=3,r=5,q=9)
    for _ in range(6):
        for (team,side),rows in groups.items():
            seat=int(side=="black")
            for r in rows:
                if r["id"] in used:continue
                g=read_game(ROOT/r["path"]);key=opening(g)
                if key in exclude or len(key.split())!=8 or g["timeControl"]!={"baseSeconds":180,"incrementSeconds":2}:continue
                assert r["sha256"]==sha(ROOT/r["path"])
                frames=g["frames"];tracker=ObservationTracker(not seat);history=[];eligible=[]
                for t in range(1,21):
                    ply=2*(t-1)+seat
                    if ply+1>=len(frames):break
                    views=[frames[j][side] for j in range(0 if t==1 else ply-1,ply+1)]
                    for v in views:tracker.observe(v)
                    legal=sorted(tracker.legal_moves(),key=lambda a:a.uci())
                    observed=views[-1];menu=[a.uci() for a in legal if values.get(observed[a.to_square].lower(),0)+(values.get(chess.piece_symbol(a.promotion),0)-1 if a.promotion else 0)>=3]
                    history.append(dict(turn=t,views=views,previous="-" if t==1 else frames[ply-1]["move"],bank=frames[ply]["clocks"][seat]))
                    if t>=6 and menu:eligible.append((stable(p["id"],r["id"],t),t,menu))
                    if t<20:tracker.record_move(chess.Move.from_uci(frames[ply+1]["move"]))
                if not eligible:continue
                _,t,menu=min(eligible);seed=int(stable("secured",r["id"])[:12],16)
                result.append(dict(id=r["id"],side=side,seed=seed,packets=history[:t],menu=menu))
                receipts.append(dict(game=r["id"],team=g[side],version=g[side+"Version"],side=side,turn=t,opening=key,path=r["path"],digest=r["sha256"]))
                used.add(r["id"]);exclude.add(key);break
    return result,receipts

def run(path):
    p=read(path);cases,meta=private_cases(p)
    assert len({r["opening"] for r in meta})==len(meta)
    save(ROOT/p["packets"],cases);save(ROOT/p["labelsSource"],meta)
    print(Counter(r["team"] for r in meta))
if __name__=="__main__":run(Path(sys.argv[1]))
