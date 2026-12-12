"""Audit private action receipts and assess their consequences on the held-out referee positions."""
from collections import Counter
from pathlib import Path
from statistics import mean
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.suffix_witness.agreement import scores, decision
from benchmarks.suffix_witness.banked_recovery import events
from benchmarks.suffix_witness.probe_v3 import audit_witness
from benchmarks.emergency_portfolio.policy import cheap_move, evaluate

STUDY = "sketch5-emergency-portfolio-2026-11-15-v1"


def factual(request, replay):
    board = FowBoard()
    side = request["side"] == "white"
    reps = Counter({position_key(board): 1})
    frames = replay["frames"]
    for ply, view in enumerate(request["observations"]):
        assert observation(board, side) == view == frames[ply][request["side"]]
        assert outcome(board, reps) is None
        if ply+1 < len(request["observations"]):
            move = frames[ply+1]["move"]
            if board.turn == side:
                assert move == request["ownMoves"][str(ply+1)]
            assert board.parse_uci(move) in fow_moves(board)
            board.push_uci(move)
            reps[position_key(board)] += 1
    assert board.turn == side
    return board, reps


def check_case(plan, case, row):
    base = ROOT/plan["output"]/case["id"]
    req = read(ROOT/case["private"])
    fast, full, seal = [read(base/x) for x in ("portfolio.json", "result.json", "sealed.json")]
    assert case["id"] == row["id"] == full["case"]
    cheap, complete, _ = cheap_move(req)
    assert complete and row["cheapComplete"] and cheap == row["cheap"] == fast["cheap"]
    assert row["full"] == full["full"]["move"] and row["portfolio"] == fast["selected"]
    cap = min(req["clock"]/3, req["clock"] - 2.25)
    assert 0 <= row["portfolioSeconds"] == fast["charged"] <= min(16, cap)
    assert 0 <= row["fullSeconds"] == seal["seconds"] <= cap
    side = req["side"] == "white"
    views = req["observations"]
    ledger = events(views,req["ownMoves"],side)
    cache = {}
    for cp, layers in [(fast["checkpointPly"], [fast]), (seal["checkpoint"], seal["layers"])]:
        for layer in layers:
            for path in layer["witnesses"]:
                audit_witness(path,views[cp:],ledger[cp:],side)
    for layer in seal["layers"]:
        assert layer["report"] == decision(layer["witnesses"],views[-1],req["legal"],req["original"],cache,time.monotonic()+60)
    if fast["certified"]:
        assert fast["certified"] == evaluate(fast["witnesses"],req,{},cheap,time.monotonic()+60)
        assert fast["selected"] == fast["certified"]["move"]
    else:
        assert fast["selected"] == cheap
    board, reps = factual(req,read(ROOT/case["sourceReplay"]))
    proxy = scores(board.fen(en_passant="fen"),views[-1],req["legal"],time.monotonic()+60)
    assert proxy and len(proxy)==len(req["legal"])
    arms={}
    for key in ("cheap","portfolio","full"):
        move=row[key]
        assert move in req["legal"]
        board.push_uci(move)
        k=position_key(board)
        reps[k]+=1
        end=outcome(board,reps)
        loss=bool(end and end[0]==("0-1" if side else "1-0"))
        arms[key]=dict(move=move,loss=loss,score=proxy[move][1],ending=end)
        reps[k]-=1
        board.pop()
    return dict(case=case["id"],panel=case["cohort"],ply=len(views)-1,arms=arms,
                seconds={a:row[a+"Seconds"] for a in arms},
                worlds={"portfolio":row["worlds"],"full":row["fullWorlds"]})


def summarize(rows):
    n=len(rows)
    seconds={a:sum(r["seconds"][a] for r in rows) for a in rows[0]["arms"]}
    switches=sum(r["arms"]["portfolio"]["move"]!=r["arms"]["cheap"]["move"] for r in rows)
    new_losses={a:sum(r["arms"]["portfolio"]["loss"] and not r["arms"][a]["loss"] for r in rows) for a in ("cheap","full")}
    gains={a:mean(r["arms"]["portfolio"]["score"]-r["arms"][a]["score"] for r in rows) for a in ("cheap","full")}
    return dict(n=n, seconds=seconds, secondsRatio=seconds["portfolio"]/seconds["full"],
                supported={a:sum(r["worlds"][a]>0 for r in rows) for a in ("portfolio","full")},
                switches=switches,newLosses=new_losses,meanProxyGain=gains,
                losses={a:sum(r["arms"][a]["loss"] for r in rows) for a in seconds},
                passed=switches>=2 and not any(new_losses.values()) and seconds["portfolio"]<=seconds["full"]/2 and gains["cheap"]>0)


def main():
    folder=ROOT/"results"/STUDY
    plan=read(folder/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(STUDY+".json"))
    pins={**plan["hashes"],**plan["remoteHashes"]}
    remote_only=[]
    for f,h in pins.items():
        if (ROOT/f).is_file():
            assert sha(ROOT/f)==h,f
        else:
            assert f.startswith(plan["nativeBuild"]+"/native/") and f.endswith(".so")
            remote_only.append(f)
    assert read(folder/"mechanics.json")["passed"]
    choices=read(folder/"choices.json")
    rows=[check_case(plan,c,r) for c,r in zip(plan["cases"],choices,strict=True)]
    assert len({r["case"] for r in rows})==len(rows)==24
    panels={p:summarize([r for r in rows if r["panel"]==p]) for p in ("A","B")}
    result=dict(panels=panels,overall=summarize(rows),passed=all(p["passed"] for p in panels.values()),
                remoteVerifiedOnly=remote_only,rows=rows)
    save(folder/"independent-review.json",result)
    print(panels)


if __name__=="__main__":
    with compute_slot("independent audit of sealed emergency choices"):
        main()
