"""Verify the synthetic selector on old private packets and through the referee protocol."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_paired_preference import model,playing_build
from benchmarks.v6_live_forks.build import BASE

HISTORY=ROOT/"results/sketch5-v6-forced-pairs-2026-11-20-v1/pilot"
ENGINE=ROOT/"reference/assets/stockfish14"


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def special(fen,a,b):
    board=referee.FowBoard(fen)
    return dict(row=dict(move=a,pairAlternative=b,pairOtherUtility=0.,pairNativeUtility=0.),
                ply=board.ply(),weightedSearchRoots=[[fen,.25],[fen,.75]])


def transport(out):
    packets=[(str(p.relative_to(ROOT)),read(p)) for p in sorted(HISTORY.glob("*/decision.json"))]
    assert len(packets)==61
    cases=[
        ("en passant",special("4k2r/8/8/3pP3/8/8/8/R3K3 w - d6 0 23","e5d6","e5e6")),
        ("castle",special("4k2r/8/8/8/8/8/8/4K2R w Kk - 0 23","e1g1","h1h7")),
        ("promote",special("7k/P7/8/8/8/8/8/K7 w - - 0 33","a7a8q","a7a8n")),
    ]
    compiled_input=[]
    expected=[]
    for key,d in packets+cases:
        row=d["row"]
        gap=row["pairOtherUtility"]-row["pairNativeUtility"]
        roots=d["weightedSearchRoots"]
        compiled_input.append(f'{len(roots)} {d["ply"]} {gap!r} {row["move"]} {row["pairAlternative"]}')
        compiled_input.extend(f"{w!r} {fen}" for fen,w in roots)
        expected.append((key,model.features(d)))
    run=subprocess.run([out/"transport"],input="\n".join(compiled_input)+"\n",text=True,capture_output=True,check=True)
    rows=[]
    for (name,x),line in zip(expected,run.stdout.splitlines(),strict=True):
        prediction=json.loads(line)
        if prediction is None:raise RuntimeError(f"native rejected private case {name}")
        delta=max(abs(a-b) for a,b in zip(x,prediction,strict=True))
        rows.append(dict(case=name,maxError=delta))
    (out/"transport.json").write_text(json.dumps(rows,indent=2)+"\n")
    worst=max(rows,key=lambda r:r["maxError"])
    if worst["maxError"]>=1.e-6:raise RuntimeError(f"encoder discrepancy {worst}")
    return dict(historical=len(packets),special=len(cases),worst=worst)


def protocol(out,label,binary,coeff,side,rounds,seed):
    metrics=out/(label+".jsonl")
    command=["env","-u","FOW_PREFERENCE_MODEL"]
    if coeff is not None:command+=["FOW_PREFERENCE_MODEL="+str(coeff)]
    command+=[sys.executable,"-Bu",str(Path(player.__file__).resolve()),"--role","candidate",
              "--brain",str(binary),"--engine",str(ENGINE),"--seed",str(seed),"--rounds",str(rounds),"--metrics",str(metrics)]
    seat=referee.Bot(command,side,180,2)
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    clock=180.
    moves=[]
    charged=[]
    # A deterministic sparring prefix keeps the engineering checks inexpensive.
    script=("d7d5","g8f6","e7e6","f8e7","e8g8","c7c5","b8c6") if side else (
            "d2d4","g1f3","e2e3","f1e2","e1g1","c2c4","b1c3")
    try:
        for ply in range(18):
            if referee.outcome(board,counts):break
            seat.observe(referee.observation(board,side),ply)
            menu=referee.fow_moves(board)
            if board.turn==side:
                act,elapsed=seat.move(clock)
                assert 0<=elapsed<clock
                charged.append(elapsed)
                clock+=2-elapsed
            else:
                legal=sorted(m.uci() for m in menu)
                preferred=script[min(ply//2,len(script)-1)]
                act=preferred if preferred in legal else legal[0]
            move=referee.chess.Move.from_uci(act)
            assert move in menu
            moves.append(act)
            board.push(move)
            counts[referee.position_key(board)]+=1
    finally:
        seat.close()
    rows=[json.loads(line) for line in metrics.read_bytes().splitlines()]
    assert [r["move"] for r in rows]==moves[int(not side)::2]
    offers=[i for i,r in enumerate(rows) if "preferencePrediction" in r]
    if coeff:
        assert len(offers)==1,(label,offers,moves)
        i=offers[0]
        assert i+1<len(rows) and rows[i+1]["preferenceFeedback"]==rows[i]["move"]
        assert rows[i+1]["positions"]>0 and rows[i+1]["decisionSource"]=="search"
        assert 0<=rows[i]["preferenceSeconds"]<=charged[i]
    else:
        assert not offers and all("pairAlternative" not in r for r in rows)
    return dict(moves=moves,elapsed=charged,rows=rows,offer=offers[0] if offers else None)


def run(out):
    out.mkdir(exist_ok=False)
    playing_build.build(out)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",BASE/"brain.cpp","-o",out/"original"],check=True)
    result=transport(out)
    for name,bias in (("choose",.2),("keep",-.2)):
        playing_build.write_weights(out/(name+".txt"),dict(features=model.NAMES,threshold=.05,intercept=bias,
            mean=[0.]*17,scale=[1.]*17,coef=[0.]*17))
    trials=[]
    parity=0
    for side in (True,False):
        color="white" if side else "black"
        seed=2190000000+3*int(not side)
        native=protocol(out,color+"-original",out/"original",None,side,4,seed)
        off=protocol(out,color+"-disabled",out/"brain",None,side,4,seed)
        assert native["moves"]==off["moves"]
        for a,b in zip(native["rows"],off["rows"],strict=True):
            for key in ("move","strategy","rootWorlds","positions","iterations","expansions"):
                assert a.get(key)==b.get(key),(key,a.get(key),b.get(key))
            parity+=1
        for label,rounds in (("keep",4),("choose",4),("choose",0)):
            trial=protocol(out,f"{color}-{label}-{rounds}",out/"brain",out/(label+".txt"),side,rounds,seed)
            i=trial["offer"]
            row=trial["rows"][i]
            assert (row["move"]!=row["preferenceNative"])==(label=="choose")
            assert row["move"]==(row["pairAlternative"] if label=="choose" else row["preferenceNative"])
            if rounds:
                assert trial["moves"][:2*i+int(not side)]==native["moves"][:2*i+int(not side)]
                assert row["preferenceNative"]==native["rows"][i]["move"]
                if label=="keep":assert trial["moves"]==native["moves"]
            trials.append(dict(color=color,fixedRounds=rounds,fixture=label,move=row["move"],
                native=row["preferenceNative"],alternate=row["pairAlternative"],clocked=trial["elapsed"][i],
                inference=row["preferenceSeconds"],feedback=trial["rows"][i+1]["preferenceFeedback"]))
    record=dict(transport=result,parityTurns=parity,playingCases=trials,syntheticWeights=True,
                realOutcomeLabelsRead=0,sources={p.name:digest(p) for p in [Path(__file__),Path(playing_build.__file__),
                    Path(model.__file__),*(Path(__file__).parent/n for n in ("transport.cpp","features.hpp","selector.hpp"))]},
                binaries={n:digest(out/n) for n in ("original","brain","transport")})
    (out/"summary.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(record))


if __name__=="__main__":
    with compute_slot("Native private-preference transport and referee contracts"):
        run(Path(sys.argv[1]).resolve())
