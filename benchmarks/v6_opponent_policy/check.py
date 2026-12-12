"""Simultaneously replay a real fixed-work v6 opening into an enabled and a disabled worker."""
from contextlib import ExitStack
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from benchmarks.overflow_fork.family import referee
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_opponent_policy.build import build

STABLE=("choice","positions","rootWorlds","carriedWorlds","freshWorlds","offPathWorlds",
        "iterations","expansions","infosets","pmax")


def start(scope,brain,flag,side,seed,engine):
    env=dict(os.environ)
    env.pop("FOW_EXACT_OPPONENT_POLICY",None)
    if flag:env["FOW_EXACT_OPPONENT_POLICY"]="1"
    proc=scope.enter_context(subprocess.Popen([brain,"candidate",side,str(seed),engine,"32"],
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env,bufsize=0))
    # Closing input before waiting on exit also cleans up each engine's UCI children.
    scope.callback(proc.stdin.close)
    assert proc.stdout.readline()==b"READY\n"
    return proc


def prefix(parent,brain,engine,seed):
    board=referee.FowBoard()
    repetitions=Counter({referee.position_key(board):1})
    banks=[180.,180.]
    actual=["-","-"]
    views=[[],[]]
    trace=[]
    with ExitStack() as scope:
        actors=[[start(scope,b,flag,s,seed+i*1000000,engine)
                 for b,flag in ((parent,False),(brain,False),(brain,True))]
                for i,s in enumerate(("w","b"))]
        for ply in range(8):
            if referee.outcome(board,repetitions):break
            seat=ply%2
            for i in range(2):views[i].append(referee.observation(board,i==0))
            rows=[]
            charge=0.
            for proc in actors[seat]:
                begin=time.monotonic()
                packet=player.wire(ply//2+1,actual[seat],"-",banks[seat],begin+min(60,banks[seat]),views[seat])
                proc.stdin.write(packet)
                line=proc.stdout.readline()
                if not line:raise RuntimeError("private policy worker exited")
                rows.append(json.loads(line))
                if len(rows)==1:charge=time.monotonic()-begin
            original,control,test=rows
            assert all(original[k]==control[k] for k in STABLE)
            assert not any("opponentPolicyBindings" in r for r in (original,control))
            legal={m.uci() for m in referee.fow_moves(board)}
            assert test["choice"] in legal and original["choice"] in legal
            trace.append(dict(white=seat==0,ply=ply,views=views[seat],previous=actual[seat],
                              native=original["choice"],candidate=test["choice"],
                              bindings=test["opponentPolicyBindings"],bank=banks[seat]))
            actual[seat]=original["choice"];views[seat]=[]
            board.push_uci(actual[seat]);repetitions[referee.position_key(board)]+=1
            banks[seat]+=2-charge
    return trace


def check(parent,brain,engine,seed,output):
    games=[]
    for i in range(8):
        trace=prefix(parent,brain,engine,seed+i)
        (output/f"prefix-{i}.json").write_text(json.dumps(trace,indent=2))
        games.append(trace)
    switches=[r for t in games for r in t if r["native"]!=r["candidate"]]
    switched_games=sum(any(r["native"]!=r["candidate"] for r in t) for t in games)
    assert all(any(r["bindings"] for t in games for r in t if r["white"]==side) for side in (True,False))
    result=dict(changed=len(switches),white=sum(r["white"] for r in switches),gamesChanged=switched_games,
                decisions=sum(map(len,games)),offParity=True)
    result["passed"]=switched_games>=4 and 0<result["white"]<len(switches)
    (output/"qualification.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result),flush=True)
    return result


if __name__=="__main__":
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=False)
    parent=Path("results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1")
    book=Path("results/local-v6-opponent-policy-support-2026-11-21-v1/table.json")
    build(parent,book,out)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",parent/"sources/brain.cpp","-o",out/"parent-brain"],check=True)
    check(out/"parent-brain",out/"brain",Path("reference/assets/stockfish14").resolve(),2291840100,out)
