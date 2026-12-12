"""Freeze private support and per-move certificates, then compare them with the referee."""
import argparse
from collections import Counter
import ctypes as ct
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).parent
DESIGN = HERE/"design.json"
Masks = ct.c_uint64 * 7


def library(path):
    lib = ct.CDLL(str(path))
    maskp = ct.POINTER(ct.c_uint64)
    for name, result, inputs in (
        ("sh_new", ct.c_void_p, [ct.c_int]), ("sh_delete", None, [ct.c_void_p]),
        ("sh_masks", None, [ct.c_void_p, maskp]), ("sh_view", None, [ct.c_char_p, ct.c_int, maskp]),
        ("sh_step", ct.c_int, [ct.c_void_p, ct.c_char_p, ct.c_char_p, ct.c_char_p]),
        ("sh_threat", ct.c_int, [maskp, ct.c_char_p, ct.c_int, ct.c_char_p])):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, inputs
    return lib


def forecast(lib, side, views, own, source):
    """No referee boards, opposing UCI moves or game outcomes enter this function."""
    tracker = ObservationTracker(side)
    handle = lib.sh_new(side)
    assert handle
    layouts, decisions, costs = [], [], []
    try:
        for ply, view in enumerate(views):
            current = view.encode()
            if ply:
                action = own.get(ply-1)
                start = time.perf_counter_ns()
                ok = lib.sh_step(handle, views[ply-1].encode(), current, action.encode() if action else None)
                costs.append((time.perf_counter_ns()-start)/1e6)
                if not ok: raise ValueError(f"no surviving symbolic branch at ply {ply}")
            mem, static = Masks(), Masks()
            lib.sh_masks(handle,mem)
            lib.sh_view(current,side,static)
            layouts.append(list(mem))
            tracker.observe(view)
            if ply not in own: continue
            actions = sorted(m.uci() for m in tracker.legal_moves())
            assert own[ply] in actions
            def verdict(masks):
                return [lib.sh_threat(masks,current,side,m.encode()) for m in actions]
            decisions.append(dict(ply=ply,source=source[ply],move=own[ply],actions=actions,
                                  history=verdict(mem),sight=verdict(static)))
            tracker.record_move(chess.Move.from_uci(own[ply]))
    finally:
        lib.sh_delete(handle)
    return layouts, decisions, costs


def adjudicate(meta, frames, layouts, decisions):
    side=meta["side"]=="white"
    board = FowBoard()
    by_ply={r["ply"]:r for r in decisions}
    counts=Counter()
    examples=[]
    for ply, (frame, contents) in enumerate(zip(frames,layouts,strict=True)):
        if ply:
            board.push_uci(frame["move"])
        assert observation(board,side)==frame[meta["side"]]
        for sq, c in enumerate(frame["board"]):
            role = 0 if c=="-" or c.isupper()==side else " pnbrqk".index(c.lower())
            assert contents[role] & (1<<sq), (meta["game"],ply,sq,c,"lost actual content")
        counts["views"]+=1
        if ply not in by_ply:continue
        r=by_ply[ply]; menu=r["actions"]
        assert menu==sorted(m.uci() for m in fow_moves(board))
        historic, current=r["history"],r["sight"]
        fatal=[]
        for m, h, v in zip(menu,historic,current,strict=True):
            board.push_uci(m)
            danger=board.is_attacked_by(not side,board.king(side))
            board.pop()
            assert (h!=0 or not danger) and (h!=2 or danger), (meta["game"],ply,m,h,danger)
            assert (v!=0 or not danger) and (v!=2 or danger)
            assert v==1 or v==h, (meta["game"],ply,m,"history lost visible fact")
            if danger:fatal.append(m)
        counts["ownTurns"]+=1
        counts["legalActions"]+=len(menu)
        counts["certainlySafe"]+=historic.count(0)
        counts["sightSafe"]+=current.count(0)
        counts["certainlyFatal"]+=historic.count(2)
        counts["sightFatal"]+=current.count(2)
        i=menu.index(r["move"])
        emerg=r["source"]=="emergency"
        counts["emergencies"]+=emerg
        new_safe=[m for m,v,h in zip(menu,current,historic) if v!=0 and h==0 and m!=r["move"]]
        new_fatal=[m for m,v,h in zip(menu,current,historic) if v!=2 and h==2]
        if new_safe: counts["newSafeAlternativeTurns"]+=1
        if new_fatal: counts["newFatalEvidenceTurns"]+=1
        if emerg:
            counts["emergencyNewSafeAlternative"]+=bool(new_safe)
            counts["emergencyAnyCertifiedSafe"]+=0 in historic
            counts["emergencyPlayedCertifiedSafe"]+=historic[i]==0
            counts["emergencyFatalPlayed"]+=r["move"] in fatal
            counts["emergencyFatalWithCertifiedAlternative"]+=r["move"] in fatal and 0 in historic
        if new_fatal and r["move"] in new_fatal:counts["playedNewlyProvenFatal"]+=1
        if emerg and r["move"] in fatal and 0 in historic or r["move"] in new_fatal:
            examples.append(dict(ply=ply,source=r["source"],move=r["move"],view=frame[meta["side"]],
                                 privateVerdict=historic[i],refereeFatal=fatal,
                                 safe=[m for m,h in zip(menu,historic) if h==0]))
    return dict(game=meta["game"],side=meta["side"],seed=meta["seed"],counts=counts,examples=examples)


def run(split):
    spec=read(DESIGN)
    out=ROOT/"results"/spec["id"]
    manifest=ROOT/spec["inputs"]
    with compute_slot("private single-mover support "+split):
        if split=="train":
            out.mkdir(exist_ok=False)
            subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",HERE/"domains.cpp","-o",out/"domains.so"],check=True)
            paths=[DESIGN,Path(__file__),HERE/"domains.cpp",ROOT/"native/belief.cpp",manifest,
                   ROOT/"vendor/mit-starter/referee.py",ROOT/"vendor/mit-starter/uniform_random.py",out/"domains.so"]
            save(out/"pins.json",{str(p.relative_to(ROOT)):sha(p) for p in paths})
        for f,h in read(out/"pins.json").items():assert sha(ROOT/f)==h,f
        assert not (out/(split+".json")).exists()
        if split=="test":assert read(out/"train.json")["allVerified"]
        lib=library(out/"domains.so")
        costs, rows=[],[]
        for meta in read(manifest):
            if meta["split"]!=split:continue
            for path,digest in meta["pins"].items():assert sha(ROOT/path)==digest,path
            frames=read(ROOT/meta["game"]/"replay.json")["frames"]
            side=meta["side"]=="white"
            private=[f[meta["side"]] for f in frames]
            own={i:f["move"] for i,f in enumerate(frames[1:]) if (i%2==0)==side}
            log_path,= (ROOT/p for p in meta["pins"] if p.endswith(".jsonl"))
            source={r["ply"]:r["source"] for r in map(json.loads,log_path.read_text().splitlines())}
            assert own.keys()==source.keys()
            try:
                layouts,results,seconds=forecast(lib,side,private,own,source)
                rows.append(adjudicate(meta,frames,layouts,results))
                costs.extend(seconds)
            except Exception as e:
                save(out/(split+"-failure.json"),dict(game=meta["game"],error=repr(e),completed=len(rows)))
                raise
        total=sum((r["counts"] for r in rows),Counter())
        costs.sort()
        games=lambda k:sum(r["counts"][k]>0 for r in rows)
        p99=costs[math.ceil(.99*len(costs))-1]
        certified=games("emergencyNewSafeAlternative")
        summary=dict(games=len(rows),counts=total,gameCounts={k:games(k) for k in
                     ("emergencies","emergencyNewSafeAlternative","newFatalEvidenceTurns","playedNewlyProvenFatal",
                      "emergencyFatalWithCertifiedAlternative")},p99UpdateMs=p99,p50UpdateMs=costs[len(costs)//2],
                     allVerified=True,actionGate=bool(split=="test" and certified>=4 and p99<=5))
        save(out/(split+".json"),dict(**summary,rows=rows))
        print(json.dumps(summary))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("split",choices=("train","test"))
    run(p.parse_args().split)
