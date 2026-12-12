"""Continue an unresolved legal escape with both v7 seats' complete private histories."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import shutil
import sys

from benchmarks.greek_gift_model.expert_choice_study import replay_private_prefix, live, audit_frames
from benchmarks.v7_opening_clocks import prepared_reply_study as base

DESIGN=Path(__file__).with_name("live_escape_playout_protocol.json")
PLAN=base.read(DESIGN)
OUT=base.ROOT/"results"/PLAN["id"]
SOURCE=base.ROOT/"results"/PLAN["source"]
GEOMETRY=base.ROOT/"results"/PLAN["geometry"]/"result.json"


def play(args):
    group, alternative, seed=args
    dest=OUT/(group["game"]+"-"+alternative+"-"+str(seed))
    dest.mkdir()
    folder=SOURCE/group["game"]
    with gzip.open(folder/"replay.json.gz","rt") as f:
        source=json.load(f)
    traces={side:[json.loads(s) for s in (folder/(side+".jsonl")).read_text().splitlines()] for side in ("white","black")}
    assert source["reason"]=="King capturable" and source["frames"][-1]["move"]==group["original"]
    side=group["loser"]
    case=dict(side=side,ply=len(source["frames"])-2,prefix=source["frames"][:-1],
              postDecisionClocks=source["frames"][-1]["clocks"],futureSeeds=[seed],native=alternative,expert=group["original"])
    binary=base.ROOT/"results/local-v7-prepared-replies-2026-11-22-v1/pristine"
    with ExitStack() as scope:
        board,seats,prefix=replay_private_prefix({"stockfish":str(base.ENGINE)},case,binary,0,scope)
        assert all(row["positions"]==traces["white" if i%2==0 else "black"][i//2]["positions"] for i,row in enumerate(prefix))
        assert seats[board.seat].context[1]==alternative
        base.save(dest/"prefix.json",dict(seed=seed,counts=len(prefix),source=base.hash_file(folder/"replay.json.gz"),
                                          final=prefix[-1],archiveMove=group["original"],substituted=alternative))
        assert live.commit(board,{"move":alternative}) is None
        assert all(abs(a-b)<1e-5 for a,b in zip(board.clocks,case["postDecisionClocks"],strict=True))
        start=len(board.trace)
        result=live.play(board,seats,800)
        if result is None:
            raise RuntimeError("800-ply research horizon")
        live.log_game(dest,"continuation",board,result)
        assert result["result"] in ("1-0","0-1","1/2-1/2")
        audit_frames(dict(frames=board.frames,**result),800)
        score=.5 if result["result"]=="1/2-1/2" else float((result["result"]=="1-0")==(side=="white"))
        record=dict(**result,seed=seed,side=side,move=alternative,remainingPlies=len(board.trace)-start,points=score)
        base.save(dest/"score.json",record)
        return record


def main():
    geometry=base.read(GEOMETRY)
    branches=[(group,e["move"]) for group in geometry["games"] for e in group["escapes"]
              if e.get("refereeForcing")==[]]
    assert [(g["game"],m) for g,m in branches]==[("self-0","e1f1")]
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN,OUT/"protocol.json")
    manifest=base.read(SOURCE/"manifest.json")
    pins=base.read(base.ROOT/"results/local-v7-prepared-replies-2026-11-22-v1/build.json")
    assert pins["archive"]==base.read(base.ROOT/"submission/selected/current.json")["sha256"]
    assert pins["pristine"]==base.hash_file(base.ROOT/"results/local-v7-prepared-replies-2026-11-22-v1/pristine")
    assert base.hash_file(base.ENGINE)==pins["stockfish"] and all(base.hash_file(base.MODEL/n)==h for n,h in pins["models"].items())
    assert all(base.hash_file(SOURCE/"inference"/n)==h for n,h in manifest["packagedPython"].items())
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(SOURCE/"inference/benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
    base.save(OUT/"manifest.json",dict(code=base.hash_file(Path(__file__)),protocol=base.hash_file(DESIGN),inputs=pins,
                                      geometry=base.hash_file(GEOMETRY),live=base.hash_file(SOURCE/"result.json")))
    with ThreadPoolExecutor(max_workers=2) as lanes:
        rows=list(lanes.map(play,[(g,m,seed) for g,m in branches for seed in range(2473561100,2473561104)]))
    base.save(OUT/"result.json",dict(results=rows,points=sum(r["points"] for r in rows),
                                    original=0,positions=len(branches),forfeits=sum(bool(r.get("failedSide")) for r in rows)))


if __name__=="__main__":
    with base.compute_slot(PLAN["id"]):
        main()
