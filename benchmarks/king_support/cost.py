"""Qualify the broader proposal before adding it to Fogitos's live search path."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from random import Random
import sys
from time import perf_counter

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def request(game):
    path=ROOT/game["folder"]
    rows=map(json.loads,(path/"candidate.jsonl").read_text().splitlines())
    chosen=next((r for r in rows if 18<=r["ply"]<=38 and len(r["roots"])==32 and r["currentWorlds"]>64),None)
    if chosen is None:
        return None
    side=game["side"];end=chosen["ply"]
    events=read(path/"replay.json")["protocol"]["events"]
    obs=[];moves={}
    for e in events:
        if e["side"]!=side or e["ply"]>end:continue
        if e["direction"]=="input" and len(e["text"])==64:
            assert e["ply"]==len(obs)
            obs.append(e["text"])
        if e["direction"]=="output" and e["ply"]<end and e["text"].startswith("move "):
            moves[str(e["ply"])]=e["text"][5:]
    assert len(obs)==end+1
    return dict(side=side,observations=obs,ownMoves=moves)


def measure(history,seed,parent,local):
    from benchmarks.checkpoint_routing.paired_reply import setup
    setup(parent,local)
    from benchmarks.checkpoint_routing.paired_reply import restore
    from benchmarks.conditional_king.policy import Reader,predict
    from benchmarks.king_posterior.build import FORECAST,RATES
    from benchmarks.king_support.proposal import select
    from benchmarks.private_danger.histogram import king_square
    from referee import FowBoard,observation
    import numpy as np
    import chess
    reader=Reader(history["side"]=="white",read(ROOT/RATES)["rates"])
    for view in history["observations"]:reader.accept(view)
    model=read(ROOT/FORECAST/"model.json")
    native,_=restore(history,seed)
    size=native.size()
    # A deterministic full-replay ledger can differ from the original deadline-limited ledger.
    if size<32:
        return dict(eligible=False,reason="rebuilt current endpoint below 32",size=size)
    durations=[]; squares=[]; digests=[]
    for draw in range(3):
        rng=Random(seed+1000*(1+draw))
        start=perf_counter()
        indices=rng.sample(range(size),min(1000,size))
        pool=native.get_by_index(indices)
        drawstate=rng.getstate()
        boards,weights,counts=select(pool,reader,model,32,rng)
        durations.append((perf_counter()-start)*1000)
        squares.append(len(counts))
        rng.setstate(drawstate)
        assert (boards,weights,counts)==select(pool,reader,model,32,rng)
        assert len(indices)==len(set(indices)) and len(pool)==len(indices) and len(boards)==32
        assert all(observation(FowBoard(f),reader.white)==history["observations"][-1] for f in boards)
        assert Counter(boards)<=Counter(pool)
        assert all(w>0 for w in weights) and isclose(sum(weights),32.)
        groups=Counter()
        for fen,w in zip(boards,weights,strict=True):
            groups[king_square(fen,"k" if reader.white else "K")]+=w/32
        row=reader.features(counts)
        p=dict(zip(row["squares"],predict(row,model),strict=True))
        z=sum(p[s] for s in groups)
        assert all(isclose(groups[s],p[s]/z) for s in groups)
        assert len(counts)>32 or groups.keys()==counts.keys()
        digests.append(sha256(json.dumps([boards,weights],separators=(",",":")).encode()).hexdigest())
    return dict(eligible=True,size=size,secondsCheckpointsMs=durations,locations=squares,drawHashes=digests,
                privatePly=len(history["observations"])-1,side=history["side"])


def one(args):
    g,i,p,out=args
    history=request(g)
    if history is None:
        row=dict(eligible=False,reason="no qualifying archived context")
    else:
        save(out/f"private-{i:02d}.json",history)
        row=measure(history,461118001+i,ROOT/p["parentPackage"],False)
    save(out/f"case-{i:02d}.json",row)
    return row


def run(plan):
    sys.path.append(str(ROOT/plan["parentPackage"]/"runtime/site-packages"))
    import numpy as np
    output=ROOT/plan["output"]
    with compute_slot(plan["id"]):
        output.mkdir(exist_ok=False);save(output/"protocol.json",plan)
        for name,h in {**plan["hashes"],**plan["remoteHashes"]}.items(): assert sha(ROOT/name)==h,name
        origin=ROOT/plan["origin"];parent=read(origin/"protocol.json")
        assert parent==read(ROOT/plan["parentProtocol"])
        closed=read(origin/"review.json")
        assert closed["games"]==128 and closed["failures"]==0
        games=[]
        for seed in range(461117101,461117107):
            for side in ("white","black"):
                g,=[x for x in parent["games"] if x["seed"]==seed and x["color"]==side and x["opponent"]=="frozen" and x["arm"]=="posterior"]
                folder=origin/g["arm"]/g["id"]/"game"
                assert read(folder/"audit.json")["passed"]
                games.append(dict(folder=str(folder.relative_to(ROOT)),side=side,seed=seed,
                                  replay=sha(folder/"replay.json"),telemetry=sha(folder/"candidate.jsonl")))
        save(output/"inputs.json",games)
        with ProcessPoolExecutor(max_workers=4) as workers:
            rows=list(workers.map(one,[(g,i,plan,output) for i,g in enumerate(games)]))
        ok=[r for r in rows if r["eligible"]]
        times=[x for r in ok for x in r["secondsCheckpointsMs"]]
        q=float(np.quantile(times,.95)) if times else None
        passed=(len(ok)>=6 and len({k["side"] for k in ok})==2 and sum(max(k["locations"])>1 for k in ok)>=4
                and q<=20 and max(times)<=40)
        result=dict(passed=passed,sourceGames=len(rows),eligible=len(ok),multipleLocationCases=sum(max(r["locations"])>1 for r in ok),
                    p95Ms=q,maxMs=max(times) if times else None,medianMs=float(np.median(times)) if times else None,rows=rows)
        save(output/"review.json",result)
        print({k:v for k,v in result.items() if k!="rows"})


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--plan",required=True,type=Path)
    args=p.parse_args()
    run(read(args.plan))
