"""Separate expensive move scoring from cheap coverage of plausible opponent replies."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import hashlib
import os
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, outcome, position_key, observation
from benchmarks.full_belief.rollout_budget import Seat
from benchmarks.full_belief.opponent_memory import reply_distribution
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player

DESIGN = Path(__file__).with_name("reply_support_design.json")
INPUT = ROOT/"results/local-all-world-reply-inputs-2026-11-18-v1"


def register():
    method = read(DESIGN)
    old = read(ROOT/"results/local-opponent-memory-inputs-2026-11-18-v1/private.json")
    seeds={r["seed"] for r in old}; openings={r["opening"] for r in old}
    pool=ROOT/method["source"]; population=read(pool/"protocol.json"); seal=read(pool/"receipt.json")
    remote={}; cases=[]; excluded=[]; unreached=0
    for c in population["cases"]:
        # Future frames are never passed to the forecaster. Registration reads the opening only.
        frames=read(ROOT/c["game"]/"replay.json")["frames"]
        op=" ".join(f["move"] for f in frames[1:9])
        if c["seed"] in seeds or op in openings:
            excluded.append(c["id"]);continue
        a=read(ROOT/c["private"])
        own_log={r["ply"]:r["move"] for r in map(json.loads,(ROOT/c["game"]/"candidate.jsonl").read_text().splitlines())}
        file=pool/c["id"]/"capture.json"
        assert seal["captures"][c["id"]+"/capture.json"]==sha(file)
        captures=read(file)
        unreached+=2-len(captures)
        for s in captures:
            ply=s["ply"]; p=pool/c["id"]/s["pool"]; remote[str(p.relative_to(ROOT))]=s["sha256"]
            turn=next(r for r in a["turns"] if r["ply"]==ply)
            cases.append(dict(id=c["id"],ply=ply,game=c["game"],seed=c["seed"],opponent=c["opponent"],
                              view=s["view"],own=own_log[ply],live=turn["roots"],
                              pool=str(p.relative_to(ROOT)),size=s["size"],matched=bool(s["matchesRecordedWork"] and s["liveSize"]==s["size"] and not s["missingLoggedFens"] and s["traceCoverage"]=="exact")))
    INPUT.mkdir(exist_ok=False)
    save(INPUT/"sources.json",dict(cases=cases,excluded=excluded,unreached=unreached,parentReceipt=sha(pool/"receipt.json")))
    files=[Path(__file__),DESIGN,INPUT/"sources.json",ROOT/method["model"]]
    files += [ROOT/f for f in ("benchmarks/full_belief/opponent_memory.py","benchmarks/full_belief/rollout_budget.py",
             "benchmarks/full_belief/survival_actor.py","benchmarks/submission_composition/study.py",
             "benchmarks/compute_slot.py","vendor/mit-starter/referee.py","vendor/mit-starter/uniform_random.py",
             "research/full_menu_player.py")]
    plan=dict(id=method["id"],method=method,inputs=str((INPUT/"sources.json").relative_to(ROOT)),output="results/"+method["id"],
              hashes={str(f.relative_to(ROOT)):sha(f) for f in files},remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(method["id"]+".json"),plan)
    print(len(cases),"anchors",unreached,"missing",len(excluded),"games overlapping")


def cheap(fen,action):
    board=FowBoard(fen)
    assert board.is_pseudo_legal(action)
    board.push(action)
    # All official outcomes except pre-root repetition. King exposure is checked first.
    end=outcome(board,Counter([position_key(board)]))
    if end:return ("terminal",)
    return tuple(m.uci() for m in fow_moves(board))


def simple(fens,action):
    sums=Counter()
    for fen in fens:
        menu=cheap(fen,action)
        mass=1./len(menu)
        for key in menu:sums[key]+=mass
    return {k:v/len(fens) for k,v in sums.items()}


def neural(fens,action,case):
    sums=Counter()
    for fen in fens:
        board=FowBoard(fen)
        side=not board.turn
        assert observation(board,not side)==case["view"]
        seat=Seat(side,board.castling_rights & board.occupied_co[side]);seat.see(observation(board,side))
        dist=reply_distribution(MODEL,board,{side:seat},action,case["ply"])
        sums.update(dist)
    return {k:v/len(fens) for k,v in sums.items()}


def forecast(task):
    case,seed=task
    base=dict(id=case["id"],ply=case["ply"],matched=case["matched"],size=case["size"])
    if not case["size"]:
        return dict(**base,skipped="empty")
    with gzip.open(ROOT/case["pool"],"rt") as f:fens=f.read().splitlines()
    assert len(fens)==case["size"]
    rng=random.Random(hashlib.sha256(f"{seed}/{case['id']}/{case['ply']}".encode()).digest())
    draw=rng.sample(fens,min(512,len(fens)))
    action=chess.Move.from_uci(case["own"])
    out={};times={}
    for k,fn,domain in (("neural32",neural,draw[:32]),("cheap32",simple,draw[:32]),
                         ("cheap512",simple,draw),("cheapFull",simple,fens),("neuralLive",neural,case["live"])):
        if not domain:continue
        start=time.perf_counter()
        out[k]=fn(domain,action,case) if fn is neural else fn(domain,action)
        times[k]=time.perf_counter()-start
        assert abs(sum(out[k].values())-1.)<1e-7
    for k in ("cheap32","cheap512","cheapFull"):
        out["blend"+k[5:]]={r:.875*out["neural32"].get(r,0.)+.125*out[k].get(r,0.)
                            for r in set(out["neural32"])|set(out[k])}
    return dict(**base,predictions=out,times=times)


def init(model):
    global MODEL
    MODEL=Player(model)


def run(path):
    p=read(path); method=p["method"]; out=ROOT/p["output"]
    with compute_slot(p["id"]):
        out.mkdir(exist_ok=False);save(out/"protocol.json",p)
        try:
            assert all(sha(ROOT/f)==h for f,h in {**p["hashes"],**p["remoteHashes"]}.items())
            cpus=sorted(os.sched_getaffinity(0));workers=min(len(cpus),48)
            save(out/"hardware.json",dict(cpus=cpus,workers=workers,gpus=0,load=os.getloadavg()))
            cases=read(ROOT/p["inputs"])["cases"]
            with ProcessPoolExecutor(workers,initializer=init,initargs=(ROOT/method["model"],)) as pool:
                tasks=[(r,method["seed"]) for r in sorted(cases,key=lambda r:-r["size"])]
                results=list(pool.map(forecast,tasks))
            save(out/"forecasts.json",results)
            save(out/"seal.json",dict(plan=sha(path),forecasts=sha(out/"forecasts.json"),cases=len(results)))
        except BaseException as exc:
            save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    if sys.argv[1]=="register":
        with compute_slot("register full-belief reply coverage"):register()
    else:run(Path(sys.argv[1]))
