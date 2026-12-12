"""Play both moves on every endpoint consistent with one side's actual private transcript."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from benchmarks.v6_opponent_history import siblings
from benchmarks.v7_information_cost import queen_memory as study

base=study.base
PLAN=base.read(Path(__file__).with_name("whole-belief-protocol.json"))
OUT=base.ROOT/"results"/PLAN["id"]
SEEDS=(2695240000,2695240001)
NATIVE="""
#include "belief.cpp"
#include <iostream>
int main(){
    initialize();
    Pool pool(true,4000000);
    std::string token;
    while(std::getline(std::cin,token)){
        const int rc=token.rfind("move ",0)==0?fb_move(&pool,token.c_str()+5):fb_observe(&pool,token.c_str(),0.);
        if(rc){std::cerr<<pool.error;return 1;}
    }
    for(const auto& b:pool.states)std::cout<<to_fen(b)<<'\\n';
}
"""


def full_private_set():
    original=base.read(study.OUT/"inputs.json")["paths"][1]
    views=study.path_record(original)[2][True]
    observations=[x for x in views if not x.startswith("move ")]
    actions={i:original[i] for i in range(0,len(original),2)}
    # Any attempt to truncate the enumerator is an integrity failure.
    paths=siblings.private_paths(observations,actions,True,100000,None)
    groups=defaultdict(list)
    for path in paths:
        board,counts,hist=study.path_record(path)
        assert hist[True]==views and board.piece_at(35).symbol()=="q"
        assert sorted(m.uci() for m in study.live.referee.fow_moves(board))==base.read(study.OUT/"inputs.json")["legal"]
        groups[board.fen(en_passant="fen",promoted=True)].append(path)
    archive=base.read(base.ROOT/"submission/selected/current.json")
    assert base.hash_file(base.ROOT/archive["archive"])==archive["sha256"]=="c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"
    with ZipFile(base.ROOT/archive["archive"]) as z:
        (OUT/"belief.cpp").write_bytes(z.read("native/belief.cpp"))
        assert all(z.read("model/"+n)==(base.MODEL/n).read_bytes() for n in ("0.npz","1.npz"))
    (OUT/"enumerate.cpp").write_text(NATIVE)
    subprocess.run(["c++","-O3","-std=c++17",OUT/"enumerate.cpp","-o",OUT/"enumerate"],check=True)
    output=subprocess.run([OUT/"enumerate"],input="\n".join(views)+"\n",text=True,capture_output=True,check=True)
    native=output.stdout.splitlines()
    assert len(groups)==len(native)==15 and set(native)==set(groups)
    assert tuple(original) in paths
    rows=[]
    for i,(fen,options) in enumerate(sorted(groups.items())):
        for seed in SEEDS:
            def rank(path):
                return sha256((str(seed)+"|"+" ".join(path)).encode()).digest()
            path=min(options,key=rank)
            rows.append(dict(world=i,seed=seed,fen=fen,path=list(path),pathCount=len(options),
                             original=tuple(original) in options))
    base.save(OUT/"roster.json",dict(inputs=base.hash_file(study.OUT/"inputs.json"),native=native,
              paths=[list(p) for p in paths],private=views,rows=rows))
    return rows


def pair(row):
    g=study.live.Game()
    for move in row["path"]:
        g.clocks[g.seat]=178.
        assert study.live.commit(g,{"move":move}) is None
    assert g.clocks==[180.,180.]
    prefix=g.frames
    records={}
    receipts=[]
    for move in sorted(study.ACTIONS,key=lambda m:sha256(f"{row['world']}|{row['seed']}|{m}".encode()).digest()):
        other=next(m for m in study.ACTIONS if m!=move)
        case=dict(side="white",ply=8,prefix=prefix,postDecisionClocks=[180.,180.],futureSeeds=[row["seed"]],native=move,expert=other)
        dest=OUT/"pairs"/f"{row['world']:02}-{row['seed']}"
        dest.mkdir(parents=True,exist_ok=True)
        with ExitStack() as scope:
            board,seats,history=study.replay_private_prefix(dict(stockfish=str(base.ENGINE)),case,base.OUT/"pristine",24,scope)
            receipts.append(history[-1])
            assert study.live.commit(board,{"move":move}) is None and board.clocks==[180.,180.]
            result=study.live.play(board,seats,800)
            assert result
            study.live.log_game(dest,move,board,result)
            study.audit_frames(dict(frames=board.frames,**result),800)
            records[move]=dict(points={"1-0":1.,"1/2-1/2":.5,"0-1":0.}[result["result"]],
                outcome=result,first=[f["move"] for f in board.frames[9:12]],
                plies=len(board.trace),hash=base.hash_file(dest/(move+".json.gz")))
    assert receipts[0]==receipts[1] and receipts[0]["positions"]==15
    record=dict(**row,arms=records,ordinary=receipts[0])
    base.save(dest/"pair.json",record)
    return record


def summarize(rows):
    arms=study.ACTIONS
    def points(subset,weights):
        return {m:sum(r["arms"][m]["points"]*w for r,w in zip(subset,weights,strict=True)) for m in arms}
    for seed in SEEDS:
        same=[r["ordinary"] for r in rows if r["seed"]==seed]
        assert len(same)==15 and all(x==same[0] for x in same)
    original=[r for r in rows if r["original"]]
    rest=[r for r in rows if not r["original"]]
    groups={s:points([r for r in rows if r["seed"]==s],[1]*15) for s in SEEDS}
    paths=[r["pathCount"] for r in rows]
    gains={}
    for world in range(15):
        p=points([r for r in rows if r["world"]==world],[1,1])
        gains[world]=p[arms[0]]-p[arms[1]]
    f=sum(bool(a["outcome"]["failedSide"]) for r in rows for a in r["arms"].values())
    rg=points(rest,[1]*len(rest))
    summary=dict(pairs=len(rows),games=len(rows)*2,points=points(rows,[1]*len(rows)),bySeed=groups,
        motivatingWorld=points(original,[1]*len(original)),otherWorlds=rg,
        pathWeightedRates=points(rows,[w/sum(paths) for w in paths]),gainsByWorld=gains,
        capture=sum(r["arms"][arms[0]]["first"][1:2]==["d5e4"] for r in rows),
        recapture=sum(r["arms"][arms[0]]["first"][1:3]==["d5e4","e2e4"] for r in rows),failures=f,
        qualifiesForIndependentOrigins=not f and rg[arms[0]]>rg[arms[1]] and all(p[arms[0]]>p[arms[1]] for p in groups.values()))
    base.save(OUT/"result.json",summary)
    print(summary,flush=True)


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        pins=base.read(base.OUT/"build.json")
        assert pins["pristine"]==base.hash_file(base.OUT/"pristine") and pins["stockfish"]==base.hash_file(base.ENGINE)
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(study.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          MKL_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
        rows=full_private_set()
        base.save(OUT/"build.json",dict(native=pins["pristine"],models=pins["models"],stockfish=pins["stockfish"],script=base.hash_file(Path(__file__)),
                  enumerator=base.hash_file(OUT/"enumerate"),source=base.hash_file(OUT/"belief.cpp")))
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(pair,rows))
        summarize(results)


if __name__=="__main__":
    main()
