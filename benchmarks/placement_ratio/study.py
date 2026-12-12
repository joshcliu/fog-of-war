"""Train one conditional world ranker, seal private forecasts, then open held-out boards."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

os.environ.update(OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",VECLIB_MAXIMUM_THREADS="1")
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.king_posterior.build import FORECAST, RATES
from benchmarks.king_posterior.runtime import Instrument
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.placement_ratio.model import Features,fit,weights
from benchmarks.private_danger.predict import Sightings,proposals
from benchmarks.submission_composition.study import read,save,sha

HERE=Path(__file__).resolve().parent
PLAN=ROOT/"benchmarks/plans/sketch5-conditional-king-2026-11-17-v1.json"
OUT=ROOT/"results/local-placement-ratio-2026-11-17-v1"


def facts(replay):
    b=FowBoard()
    for frame in replay["frames"]:
        if frame["ply"]:
            b.push_uci(frame["move"])
        yield frame["ply"], b


def positions(spec, fit_stage):
    """In prediction mode consume only the seat's wire, own moves and its recorded search roots."""
    folder=ROOT/spec["source"]
    assert read(folder/"audit.json")["passed"]
    side=spec["color"];white=side=="white"
    trace={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    replay=read(folder/"replay.json")
    truths={ply:b.copy(stack=False) for ply,b in facts(replay)} if fit_stage else None
    memory=Sightings(white)
    king=Instrument(white,read(ROOT/FORECAST/"model.json"),read(ROOT/RATES)["rates"])
    visited=set();counts=Counter()
    for event in replay["protocol"]["events"]:
        if event["side"]!=side or event["direction"]!="input" or len(event["text"])!=64:
            continue
        view=event["text"];ply=event["ply"]
        assert memory.ply+1==ply
        memory.accept(view)
        king.observe(view)
        if ply not in trace or ply<12:
            continue
        idx=(ply-12)//8
        if idx in visited:
            continue
        visited.add(idx)
        r=trace[ply]; assert r["endpoint"]==r["snapshot"]["endpoint"] and r["digest"]==r["snapshot"]["digest"]
        worlds=r["roots"][:16] if fit_stage else r["roots"]
        if not worlds:
            yield "missing",None
            continue
        boards=[FowBoard(fen) for fen in worlds]
        assert all(observation(b,white)==view and b.turn==white for b in boards)
        features=Features(memory)
        if fit_stage:
            actual=truths[ply]
            assert observation(actual,white)==view
            yield "fit",[features.vector(b) for b in [actual,*boards]]
        else:
            yield "forecast",(ply,r,boards,features,king,white)


def fit_game(spec):
    rows=[];missing=0
    for tag,row in positions(spec,True):
        if tag=="fit":
            rows.append(row)
        else:
            missing+=1
    return dict(fit=rows,missing=missing)


def forecast(task):
    i,g,model=task
    rows=[]; missing=invalid=0
    for tag,data in positions(g,False):
        if tag=="missing":
            missing+=1;continue
        ply,r,boards,feature,king,white=data
        if not feature.hidden:
            continue
        loc=king.roots(boards,white)
        uni=np.repeat(1./len(boards),len(boards))
        kingw=np.array(loc.weights)/len(boards) if loc else uni
        fitted=weights([feature.vector(b) for b in boards], model)
        w=np.stack((uni,kingw,fitted))
        assert np.allclose(w.sum(axis=1),1.) and np.isfinite(w).all()
        # Per-square cell 0 means empty/own; 1..6 are opposing piece kinds.
        codes=np.array([[(b.piece_type_at(s) or 0) if (b.occupied_co[not white]&chess.BB_SQUARES[s]) else 0
                         for s in feature.hidden] for b in boards],dtype=np.int8)
        occ=np.stack([w@(codes==t) for t in range(1,7)],axis=-1)
        actions=[]
        menu=proposals(r)
        if menu:
            legal=[set(fow_moves(b)) for b in boards]
            for uci in menu:
                m=chess.Move.from_uci(uci)
                if not all(m in k for k in legal):
                    invalid+=1;continue
                exposure=w@np.array([danger(b,m,white) for b in boards],dtype=float)
                n,lost=r["kingGuard"]["counts"][uci]
                actions.append(dict(uci=uci,prob=[*exposure.tolist(),lost/n]))
        rows.append(dict(ply=ply,hidden=feature.hidden,worlds=len(boards),ess=float(1./(fitted@fitted)),
                         occupancy=occ.tolist(),actions=actions))
    # Compressed numeric data, including zero forecasts. All roles are evaluated against the same rows.
    import gzip
    dest=OUT/f"forecast-{i:03d}.json.gz"
    with dest.open("xb") as raw:
        with gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as f:
            f.write(json.dumps(rows,separators=(",",":")).encode())
    folder=ROOT/g["source"]
    return dict(i=i,source=g["source"],color=g["color"],opponent=g["opponent"],group=g["group"],
                rows=len(rows),missingRoots=missing,illegalOnSomeRoot=invalid,sha256=sha(dest),
                replay=sha(folder/"replay.json"),trace=sha(folder/"candidate.jsonl"))


def evaluate(receipt):
    import gzip
    i=receipt["i"]; folder=ROOT/receipt["source"]
    dest=OUT/f"forecast-{i:03d}.json.gz"
    assert sha(dest)==receipt["sha256"] and sha(folder/"replay.json")==receipt["replay"]
    with gzip.open(dest,"rt") as f:
        rows={r["ply"]:r for r in json.load(f)}
    white=receipt["color"]=="white"
    sq=[];joint=[];risks=[];positive=0;ess=[]
    for ply,board in facts(read(folder/"replay.json")):
        if ply not in rows:continue
        row=rows.pop(ply)
        assert board.turn==white
        view=observation(board,white)
        assert [s for s,v in enumerate(view) if v=="?"]==row["hidden"]
        truth=np.array([board.piece_type_at(s) if board.color_at(s)==(not white) else 0 for s in row["hidden"]])
        assert truth.dtype.kind in 'iu'
        labels=truth[:,None]==np.arange(1,7)[None,:]
        errors=(np.asarray(row["occupancy"])-labels)**2
        sq.append(errors[:,:,:5].sum(axis=2).mean(axis=1))
        joint.append(errors.sum(axis=2).mean(axis=1))
        ess.append(row["ess"]/row["worlds"])
        legal=set(fow_moves(board))
        for a in row["actions"]:
            m=chess.Move.from_uci(a["uci"])
            assert m in legal
            label=int(danger(board,m,white))
            positive+=label
            risks.append((np.array(a["prob"])-label)**2)
    assert not rows
    return dict(**receipt,nonking=np.mean(sq,axis=0).tolist() if sq else None,
                joint=np.mean(joint,axis=0).tolist() if sq else None,essFraction=float(np.mean(ess)) if ess else None,
                risk=np.mean(risks,axis=0).tolist() if risks else None,actions=len(risks),exposed=positive)


def reduce(scores,key):
    games=[s for s in scores if s[key] is not None]
    groups=defaultdict(list); by_op=defaultdict(list)
    for g in games:
        groups[g["group"]].append(g[key])
        by_op[g["opponent"]].append(g[key])
    # Game-mean estimand. Resample entire variable-sized opening/seed components.
    sums=np.array([np.sum(v,axis=0) for v in groups.values()])
    ns=np.array([len(v) for v in groups.values()])
    a=sums.sum(axis=0)/ns.sum()
    ids=np.random.default_rng(729117811).integers(len(ns),size=(10000,len(ns)))
    draws=sums[ids].sum(axis=1)/ns[ids].sum(axis=1)[:,None]
    return dict(average=a.tolist(),improvement=(a[0]-a[2]).item(),
                interval=np.quantile(draws[:,0]-draws[:,2],[.025,.975]).tolist(),
                families=len(ns),games=len(games),byOpponent={k:np.mean(v,axis=0).tolist() for k,v in by_op.items()})


def main():
    p=read(PLAN)
    fit_specs=[g for g in p["games"] if g["split"]=="fit"]
    test=[g for g in p["games"] if g["split"]=="test"]
    assert len(fit_specs)==265 and len(test)==72
    for key in ("source","opening","family","group","opponentLabel"):
        assert {g[key] for g in fit_specs}.isdisjoint(g[key] for g in test),key
    design=HERE/"design.json"
    with compute_slot("train and audit all-piece private whole-board likelihood ratios"):
        OUT.mkdir(exist_ok=False)
        save(OUT/"pins.json",{str(q.relative_to(ROOT)):sha(q) for q in
                              [design,Path(__file__),HERE/"model.py",PLAN,ROOT/FORECAST/"model.json",ROOT/RATES]})
        with ProcessPoolExecutor(max_workers=4) as pool:
            train=list(pool.map(fit_game,fit_specs,chunksize=3))
            model=fit(train)
            model["missingFitRoots"]=sum(g["missing"] for g in train)
            save(OUT/"model.json",model)
            receipts=list(pool.map(forecast,[(i,g,model) for i,g in enumerate(test)],chunksize=2))
            save(OUT/"sealed.json",dict(model=sha(OUT/"model.json"),receipts=receipts))
            scores=list(pool.map(evaluate,receipts,chunksize=3))
        metrics={k:reduce(scores,k) for k in ("nonking","joint","risk")}
        passed=all(metrics[k]["interval"][0]>0 and metrics[k]["average"][2]<metrics[k]["average"][1]
                   and all(v[2]<min(v[0],v[1]) for v in metrics[k]["byOpponent"].values())
                   for k in ("nonking","risk"))
        passed &= metrics["risk"]["games"]>=40 and sum(g["actions"] for g in scores)>=300
        passed &= metrics["risk"]["average"][2]<=metrics["risk"]["average"][3]
        totals={k:sum(g[k] for g in scores) for k in ("rows","missingRoots","illegalOnSomeRoot","actions","exposed")}
        save(OUT/"game-scores.json",scores)
        result=dict(passed=bool(passed),metrics=metrics,counts=totals,fit=model["turns"],
                    forecastOrder=["uniform","king-only","whole-board","native guard (action scores only)"])
        save(OUT/"review.json",result)
        print(result,flush=True)


if __name__=="__main__":
    main()
