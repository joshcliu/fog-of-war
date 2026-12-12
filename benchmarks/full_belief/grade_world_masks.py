"""Verify every private move's full-belief attack counts and measure construction and query time."""
from collections import Counter
import gzip
import json
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.world_masks import Library, WorldIndex
from benchmarks.submission_composition.study import read, save, sha


def referee_counts(fens,moves):
    out = np.zeros((len(moves),64,2),np.int32)
    for fen,count in Counter(fens).items():
        board=FowBoard(fen)
        side=board.turn
        legal=set(fow_moves(board))
        for j,name in enumerate(moves):
            move=chess.Move.from_uci(name)
            assert move in legal
            board.push(move)
            if board.king(not side) is not None:
                for s in chess.scan_forward(board.occupied_co[side] & ~board.pawns):
                    if board.is_attacked_by(not side,s):
                        out[j,s]+=np.array([count,count*int(not board.is_attacked_by(side,s))])
            board.pop()
    return out


def contracts(lib):
    inputs=["4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 22","4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1",
            "r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1","1r2k3/P7/8/8/8/8/7p/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/4q3/4K3 w - - 0 1", "8/8/8/8/8/8/4k3/4K3 w - - 0 1"]
    n=0
    for i,fen in enumerate(inputs):
        board=FowBoard(fen);moves=[m.uci() for m in fow_moves(board)]
        fens=[fen]*(1,63,64,65,129,130)[i]
        got=WorldIndex(lib,fens).counts(moves)
        assert np.array_equal(got,referee_counts(fens,moves)) and np.array_equal(got,lib.scalar(fens,moves))
        n+=len(moves)
    # A slider and a blocker never co-occur in the same worlds in this fixture.
    a="r3k3/8/8/8/8/8/8/K6R w - - 0 1"
    b="4k3/8/8/p7/8/8/8/K6R w - - 0 1"
    fens=[a,b]*40+[a]
    m=["h1g1"]
    mat=WorldIndex(lib,fens).counts(m)
    assert mat[0,chess.A1,0]==41 and np.array_equal(mat,referee_counts(fens,m))
    try:WorldIndex(lib,[a,inputs[0]])
    except ValueError:pass
    else:raise AssertionError("accepted different own layouts")
    return n+1


def main():
    here=Path(__file__).parent
    design=here/"world_masks_design.json";p=read(design)
    out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    shared=out/"world-masks.so"
    subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",str(here/"world_masks.cpp"),"-o",str(shared)],check=True)
    lib=Library(shared)
    n_contracts=contracts(lib)
    base=ROOT/p["source"];prior=ROOT/p["prior"];cases=read(base/"protocol.json")["cases"]
    inputs={};rows=[];snapshots=0;empty=0;native_checks=0
    for case in cases:
        saved=base/case["id"]/"capture.json"
        forecasts=prior/(case["id"]+".json")
        inputs[str(saved.relative_to(ROOT))]=sha(saved)
        inputs[str(forecasts.relative_to(ROOT))]=sha(forecasts)
        for s,old in zip(read(saved),read(forecasts),strict=True):
            snapshots+=1
            if not s["size"]:
                empty+=1
                continue
            file=saved.parent/s["pool"]
            inputs[str(file.relative_to(ROOT))]=sha(file)
            assert inputs[str(file.relative_to(ROOT))]==s["sha256"]
            with gzip.open(file,"rt") as stream:fens=stream.read().splitlines()
            moves=s["moves"]
            assert len(fens)==s["size"] and s["ply"]==old["ply"] and moves==old["moves"]
            assert not any(old["forecasts"]["full"]["counts"]["16"])
            timing={}
            for method in (("scalar","index") if snapshots%2 else ("index","scalar")):
                start=time.perf_counter()
                if method=="index":
                    index=WorldIndex(lib,fens);made=time.perf_counter()
                    indexed=index.counts(moves)
                    timing["buildMs"]=1000*(made-start)
                    timing["queryMs"]=1000*(time.perf_counter()-made)
                else:
                    scalar=lib.scalar(fens,moves)
                timing[method+"Ms"]=1000*(time.perf_counter()-start)
            assert np.array_equal(indexed,scalar), (case["id"],s["ply"])
            for j,m in enumerate(moves):
                mv=chess.Move.from_uci(m)
                king=mv.to_square if mv.from_square==index.king else index.king
                assert indexed[j,king,0]==old["forecasts"]["full"]["counts"]["1"][j]
            sample=[fens[k] for k in sorted(set([0,len(fens)//2,len(fens)-1]))]
            assert np.array_equal(WorldIndex(lib,sample).counts(moves),referee_counts(sample,moves))
            native_checks+=len(sample)*len(moves)
            rows.append(dict(case=case["id"],ply=s["ply"],n=len(fens),moves=len(moves),
                             matched=s["matchesRecordedWork"],maskBytes=index.size_bytes,**timing))
            with (out/"timings.jsonl").open("a") as log:log.write(json.dumps(rows[-1])+"\n")
    scale={}
    for key,subset in {"all":rows,"8k-64k":[r for r in rows if 8192<=r["n"]<=65536],
                       "above64k":[r for r in rows if r["n"]>65536]}.items():
        if not subset:continue
        scale[key]=dict(positions=len(subset),median={m:float(np.median([r[m] for r in subset])) for m in
                               ("indexMs","scalarMs","buildMs","queryMs","maskBytes")},
                        p95TotalMs=float(np.quantile([r["indexMs"] for r in subset],.95)),
                        medianSpeedup=float(np.median([r["scalarMs"]/r["indexMs"] for r in subset])))
    cell=scale.get("8k-64k",{})
    passed=(cell.get("positions",0)>=2 and cell["median"]["indexMs"]<=100 and cell["p95TotalMs"]<=250 and cell["medianSpeedup"]>=2)
    for fn in ("world_masks_design.json","world_masks.cpp","world_masks.py","tactics.cpp","grade_world_masks.py"):
        inputs[str((here/fn).relative_to(ROOT))]=sha(here/fn)
    save(out/"inputs.json",inputs)
    result=dict(host=platform.machine(),os=platform.system(),binary=sha(shared),snapshots=snapshots,empty=empty,
                worldMoves=sum(r["n"]*r["moves"] for r in rows),positions=len(rows),directRefereeWorldMoves=native_checks,
                syntheticMoves=n_contracts,scale=scale,passed=passed)
    save(out/"review.json",result);print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("verify and profile transposed world-set tactical queries"):
        main()
