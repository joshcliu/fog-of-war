"""Private forecasts are written and sealed before referee adjudication."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
import json
import os
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard,fow_moves,observation,outcome
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.kernel import Model,conditional,mixture,normalized
from benchmarks.persistent_opponent.private_context import encode
from benchmarks.submission_composition.study import read,save,sha

PLAN=ROOT/"benchmarks/plans/contextual-history-and-replies-2026-11-16-v1.json"
OUT=ROOT/"results/local-contextual-history-2026-11-16-v1"
LIB=OUT/"context.so"


@lru_cache(maxsize=1)
def model():
    p=read(PLAN)
    return Model.load(LIB,ROOT/p["lookup"],ROOT/p["head"])


def probs(view,white,moves):
    keys,features=encode(view,white,moves)
    m=model()
    z=np.asarray(m.logits)[keys]+np.asarray(m.weights)[features].sum(1)
    odds=np.exp(z-z.max())
    return .95*odds/odds.sum()+.05/len(z)


def oracle(fen,view,own,intermediate,current):
    b=FowBoard(fen);side=b.turn
    assert observation(b,side)==view
    move=chess.Move.from_uci(own)
    if move not in fow_moves(b) or outcome(b,Counter()):return {}
    b.push(move)
    if observation(b,side)!=intermediate or outcome(b,Counter()):return {}
    other=observation(b,b.turn);menu=sorted(fow_moves(b),key=lambda m:m.uci())
    p=probs(other,b.turn,menu)
    keys=[m.from_square+(m.to_square<<6)+((m.promotion or 0)<<12) for m in menu]
    np.testing.assert_allclose(model().probabilities(other,b.turn,keys),p,rtol=1e-11,atol=1e-12)
    out={}
    for m,v in zip(menu,p):
        b.push(m)
        if observation(b,side)==current and outcome(b,Counter()) is None:
            out[m.uci()]=(b.fen(en_passant="fen",promoted=True),v,1/len(menu))
        b.pop()
    return out


def forecast_game(spec):
    p=read(PLAN);folder=ROOT/p["panel"]/spec["id"]/"game"
    side=spec["color"];r=read(folder/"replay.json");assert read(folder/"audit.json")["passed"]
    events=[e for e in r["protocol"]["events"] if e["side"]==side]
    views=[e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64]
    moves=[e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ")]
    rows=[{k:r[k] for k in ("ply","move","roots")} for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())]
    assert [r["move"] for r in rows]==moves and [r["ply"] for r in rows]==list(range(int(side=="black"),len(views),2))
    eligible=[i for i,r in enumerate(rows) if r["ply"]>=8]
    selected=set(eligible[::8]+eligible[-1:])
    forecasts=[];checked=0;positive_checks=0
    for i in sorted(selected):
        row=rows[i];before=rows[i-1];ply=row["ply"]
        previous,mid,current=views[ply-2:ply+1]
        assert before["ply"]==ply-2
        args=(previous,before["move"],mid,current)
        start=time.perf_counter()
        learned,uniform,n=conditional(model(),before["roots"],*args)
        elapsed=time.perf_counter()-start
        for fen in dict.fromkeys(before["roots"]):
            if checked>=4 and positive_checks>=2:break
            expected=oracle(fen,*args)
            actual={m:(f,w,u) for f,m,w,u in model().children(fen,*args)}
            assert actual.keys()==expected.keys(),(spec["id"],ply,actual.keys(),expected.keys())
            for m,(f,w,u) in expected.items():
                assert actual[m][0]==f,(actual[m][0],f)
                np.testing.assert_allclose(actual[m][1:],(w,u),rtol=1e-11,atol=1e-12)
            checked+=1;positive_checks+=bool(expected)
        base=normalized(Counter(row["roots"]))
        policies=[base,mixture(row["roots"],uniform),mixture(row["roots"],learned)]
        assert set(policies[1])==set(policies[2])
        for fen in policies[1]:
            b=FowBoard(fen)
            assert observation(b,b.turn)==current and b.turn==(side=="white")
        forecasts.append(dict(ply=ply,view=current,own=row["move"],policies=policies,paths=n,seconds=elapsed))
    path=OUT/(spec["id"]+".json")
    save(path,dict(spec=spec,rows=forecasts,parentChecks=checked,nonemptyChecks=positive_checks))
    return sha(path)


def labels(board,side):
    a=np.zeros(64,dtype=np.int8)
    for sq,p in board.piece_map().items():
        if p.color!=side:a[sq]=p.piece_type
    return a


def danger(board,move):
    m=chess.Move.from_uci(move)
    if m not in fow_moves(board):raise ValueError("private move menu differs")
    board.push(m);king=board.king(not board.turn)
    d=king is None or board.is_attacked_by(board.turn,king)
    board.pop()
    return int(d)


def score_game(spec):
    p=read(PLAN);folder=ROOT/p["panel"]/spec["id"]/"game"
    replay=read(folder/"replay.json");pred=read(OUT/(spec["id"]+".json"));assert pred["spec"]==spec
    table={r["ply"]:r for r in pred["rows"]};out=[]
    b=FowBoard();side=spec["color"]=="white"
    for f in replay["frames"]:
        if f["ply"]:b.push_uci(f["move"])
        row=table.get(f["ply"])
        if row is None:continue
        ps=row["policies"];hidden=np.array([c=="?" for c in row["view"]])
        assert observation(b,side)==row["view"]==f[spec["color"]]
        record={k:row[k] for k in ("ply","paths","seconds")}
        record["nativeWorlds"]=len(ps[0]);record["unionWorlds"]=len(ps[1]);out.append(record)
        if not ps[0] or not hidden.any():continue
        fens=list(ps[1]);truth=labels(b,side);real_danger=danger(b,row["own"])
        w=np.array([[p.get(f,0) for f in fens] for p in ps]);np.testing.assert_allclose(w.sum(1),1)
        states=[];threat=[]
        for fen in fens:
            world=FowBoard(fen);states.append(labels(world,side));threat.append(danger(world,row["own"]))
        states=np.asarray(states)
        actual=np.all(states==truth,axis=1)
        risk=w@threat
        # Average seven-class Brier score on squares hidden to the moving player.
        brier=np.zeros(3)
        for token in range(7):
            marginal=w@(states[:,hidden]==token)
            brier+=((marginal-(truth[hidden]==token))**2).mean(axis=1)
        record.update(brier=brier.tolist(),riskBrier=((risk-real_danger)**2).tolist(),risk=risk.tolist(),
                      actualDanger=real_danger,actualMass=(w@actual).tolist(),actualPlacementPresent=bool(actual.any()))
    return dict(spec=spec,rows=out)


def summarize(games):
    summary={}
    for metric in ("brier","riskBrier"):
        by=defaultdict(lambda:defaultdict(list))
        for g in games:
            vals=[r[metric] for r in g["rows"] if metric in r]
            if vals:by[g["spec"]["opponent"]][g["spec"]["seed"]].append(np.mean(vals,axis=0))
        effects=[];models={}
        rng=np.random.default_rng(220116001)
        for name,groups in sorted(by.items()):
            assert len(groups)==12 and all(len(v)==2 for v in groups.values())
            arr=np.stack([np.mean(g,axis=0) for _,g in sorted(groups.items())]);models[name]=arr.mean(0).tolist()
            resample=rng.integers(12,size=(20000,12));effects.append((arr[:,1]-arr[:,2])[resample].mean(1))
        interval=np.quantile(np.mean(effects,axis=0),[.025,.975]).tolist()
        summary[metric]=dict(nativeUniformActionLearned=models,pooled95GainVsUniformAction=interval)
    h=summary["brier"];r=summary["riskBrier"];allrows=[q for g in games for q in g["rows"]]
    eligible=[q for q in allrows if "riskBrier" in q]
    passed=all(c<a and c<b for a,b,c in h["nativeUniformActionLearned"].values()) and h["pooled95GainVsUniformAction"][0]>0
    passed &= sum(c-a for a,b,c in r["nativeUniformActionLearned"].values())<=0
    summary.update(passed=bool(passed),positions=len(allrows),eligible=len(eligible),withSurvivingPath=sum(q["paths"]>0 for q in allrows),
                   nativeEmpty=sum(not q["nativeWorlds"] for q in allrows),nativeActualPresent=sum(q["actualMass"][0]>0 for q in eligible),
                   unionActualPresent=sum(q["actualPlacementPresent"] for q in eligible),medianMilliseconds=1000*float(np.median([q["seconds"] for q in allrows])))
    return summary


def main():
    p=read(PLAN);panel=ROOT/p["panel"];assert read(panel/"gate.json")["completed"]
    games=[g for g in read(panel/"protocol.json")["games"] if g["stage"]=="population"]
    assert len(games)==48 and len({g["id"] for g in games})==48
    OUT.mkdir(exist_ok=False)
    try:
        subprocess.run(["c++","-std=c++17","-O3","-shared","-fPIC",str(Path(__file__).with_name("history.cpp")),"-o",str(LIB)],check=True)
        with ProcessPoolExecutor(max_workers=6) as pool:
            hashes=dict(zip((g["id"] for g in games),pool.map(forecast_game,games)))
            checks=[read(OUT/(g["id"]+".json")) for g in games]
            n=sum(q["parentChecks"] for q in checks);npositive=sum(q["nonemptyChecks"] for q in checks)
            assert n>=64 and npositive>=64
            save(OUT/"sealed.json",dict(hashes=hashes,parentsChecked=n,nonemptyParentsChecked=npositive,protocol=sha(PLAN),
                 model=sha(ROOT/p["head"]),odds=sha(ROOT/p["lookup"]),library=sha(LIB),code={n:sha(Path(__file__).with_name(n)) for n in ("history.cpp","kernel.py","history_study.py")}))
            scores=list(pool.map(score_game,games))
        save(OUT/"positions.json",scores)
        save(OUT/"review.json",summarize(scores))
        print(json.dumps(read(OUT/"review.json"),indent=2),flush=True)
    except BaseException as error:
        save(OUT/"failure.json",dict(error=repr(error)))
        raise


if __name__=="__main__":
    with compute_slot("private two-ply history weighting versus native and equal-support controls"):
        main()

