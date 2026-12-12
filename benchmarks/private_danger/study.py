"""Fit and prospectively test a private-history residual model of action-specific loss."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.predict import GEOMETRY, HISTORY, Sightings, describe, probability, proposals, select
from benchmarks.submission_composition.study import read, save, sha

PROTOCOL = ROOT/"benchmarks/plans/private-history-action-danger-v1.json"


def extract(job):
    study, game = job
    folder = ROOT/"results"/study/game["id"]/"game"
    audit = read(folder/"audit.json")
    if study == "sketch5-private-openings-2026-11-14-v1":
        previous = read(ROOT/"results/private-opening-screen-audit-2026-11-14.json")
        receipt, = [r for r in previous["games"] if r["id"] == game["id"]]
        assert receipt["serverAuditSha"] == sha(folder/"audit.json")
        assert receipt["traceSha"] == sha(folder/"candidate.jsonl") and receipt["replaySha"] == sha(folder/"replay.json")
    else:
        assert audit["passed"]
    summary = read(folder/"summary.json")
    frames = read(folder/"replay.json")["frames"]
    assert summary["failure"] is None and all(summary[k] == v for k,v in game.items())
    records = {r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    memory = Sightings(game["color"] == "white")
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    rows = []
    for ply, frame in enumerate(frames[:-1]):
        memory.accept(frame[game["color"]])
        played = frames[ply+1]["move"]
        if board.turn == memory.white:
            row = records[ply]
            assert row["move"] == played and memory.view == observation(board, board.turn)
            moves = proposals(row)
            if moves:
                # Private candidates and all features are frozen before any labels are computed.
                g = row["kingGuard"]
                features = [describe(memory,m,row) for m in moves]
                counts = [g["counts"][m] for m in moves]
                raw = [loss/n for n,loss in counts]
                offsets = [math.log((loss+.5)/(n-loss+.5)) for n,loss in counts]
                values = [g["values"][m] for m in moves]
                assert set(moves) <= {m.uci() for m in fow_moves(board)}
                labels = []
                for m in moves:
                    board.push_uci(m)
                    king = board.king(memory.white)
                    labels.append(int(king is None or board.is_attacked_by(board.turn,king)))
                    board.pop()
                if labels[0]:
                    assert ply == len(frames)-2 and summary["score"] == 0 and summary["reason"] == "King capturable"
                rows.append((ply,moves,features,offsets,raw,values,labels))
        board.push_uci(played)
        reps[position_key(board)] += 1
    assert outcome(board,reps) == (summary["result"],summary["reason"])
    return dict(id=game["id"],study=study,op=game["opponent"],seed=game["seed"],color=game["color"], rows=rows,
                trace=sha(folder/"candidate.jsonl"),replay=sha(folder/"replay.json"))


def load(studies):
    jobs = []
    for s in studies:
        path = ROOT/"results"/s
        protocol = read(path/"protocol.json")
        for game in protocol["games"]:
            if game["stage"] == "population":
                jobs.append((s,game))
    with ProcessPoolExecutor(max_workers=min(10,len(jobs),os.cpu_count() or 1)) as pool:
        games = list(pool.map(extract,jobs,chunksize=2))
    assert all(g["rows"] for g in games)
    return games


def fit(games,n):
    features, offsets, labels, weights = [],[],[],[]
    for g in games:
        for _,moves,x,u,_,_,y in g["rows"]:
            features.extend(x)
            offsets.extend(u)
            labels.extend(y)
            weights.extend([1/(len(games)*len(g["rows"])*len(moves))]*len(moves))
    x = np.asarray(features)[:,:n]
    w = np.asarray(weights)
    assert abs(w.sum()-1)<1e-9
    mean,scale = w@x, np.sqrt(w@(x-w@x)**2)
    scale = np.maximum(scale,.001)
    x = np.column_stack((np.ones(len(x)), (x-mean)/scale))
    offset, y = np.asarray(offsets), np.asarray(labels)
    beta = np.zeros(x.shape[1])
    penalty = np.full(len(beta), .0005)
    penalty[0] = 0.
    def objective(b):
        z = offset + x@b
        return w@(np.logaddexp(0,z)-y*z) + .5*penalty@(b*b)
    for step in range(60):
        z = offset+x@beta
        p = 1/(1+np.exp(-np.clip(z,-40,40)))
        derivative = x.T@(w*(p-y)) + penalty*beta
        if max(abs(derivative)) < 1e-9:
            break
        hessian = (x.T*(w*p*(1-p)))@x + np.diag(penalty)
        direction = np.linalg.solve(hessian,derivative)
        size = 1.
        while objective(beta-size*direction) > objective(beta)-.0001*size*(derivative@direction):
            size *= .5
            assert size>1e-9
        beta -= size*direction
    else:
        raise ValueError("Residual fit failed to converge")
    return dict(features=list((GEOMETRY+HISTORY)[:n]), weights=beta[1:].tolist(), intercept=beta[0],
                mean=mean.tolist(),scale=scale.tolist(),steps=step, objective=objective(beta))


def metric(game,models):
    brier = Counter()
    switches=Counter()
    rescue=Counter()
    harm=Counter()
    disagreements=[]
    exposed=0
    for ply,moves,x,offset,raw,values,y in game["rows"]:
        scores={"native":raw}
        for name,model in models.items():
            scores[name]=[probability(model,v,u) for v,u in zip(x,offset,strict=True)]
        exposed += any(y)
        for name,p in scores.items():
            brier[name]+=sum((a-b)**2 for a,b in zip(p,y,strict=True))/len(y)
            index=select(moves,p,raw,values)
            if index:
                switches[name]+=1
                gain=y[0]-y[index]
                rescue[name]+=gain>0
                harm[name]+=gain<0
                if name=="history" and gain:
                    disagreements.append(dict(ply=ply,original=moves[0],proposal=moves[index],raw=[raw[0],raw[index]],
                                              learned=[p[0],p[index]],observed=[y[0],y[index]]))
    return dict(id=game["id"],study=game["study"],op=game["op"],seed=game["seed"],color=game["color"],
                turns=len(game["rows"]), proposals=sum(len(r[1]) for r in game["rows"]), exposedTurns=exposed,
                brier={n:v/len(game["rows"]) for n,v in brier.items()}, switches=switches,rescues=rescue,
                exposuresIntroduced=harm,examples=disagreements,trace=game["trace"],replay=game["replay"])


def evaluate(games,models):
    records=[metric(g,models) for g in games]
    families=defaultdict(dict)
    for g in records:
        key=g["study"],g["op"],g["seed"]
        assert g["color"] not in families[key]
        families[key][g["color"]]=g
    groups=defaultdict(list)
    for (study,op,_),pair in families.items():
        assert set(pair)=={"white","black"}
        group=list(pair.values())
        values=[sum(r["brier"][n]-r["brier"]["history"] for r in group)/2 for n in ("native","geometry")]
        values.append(sum(r["rescues"].get("history",0)-r["exposuresIntroduced"].get("history",0) for r in group)/2)
        groups[study,op].append(values)
    rng=np.random.default_rng(114350011)
    draws=np.zeros((5000,3))
    for values in groups.values():
        a=np.asarray(values)
        indices=rng.integers(len(a),size=(len(draws),len(a)))
        draws+=a[indices].sum(axis=1)/len(families)
    intervals=np.quantile(draws,[.025,.975],axis=0).T.tolist()
    def totals(sub):
        return {name:dict(brier=float(np.mean([r["brier"][name] for r in sub])),
                          switches=sum(r["switches"].get(name,0) for r in sub),
                          affectedGames=sum(bool(r["switches"].get(name,0)) for r in sub),
                          rescued=sum(r["rescues"].get(name,0) for r in sub),
                          introduced=sum(r["exposuresIntroduced"].get(name,0) for r in sub))
                for name in ("native","geometry","history")}
    scores=totals(records)
    styles={op:totals([r for r in records if r["op"]==op])["history"] for op in sorted({r["op"] for r in records})}
    positive=sum(g["exposedTurns"] for g in records)
    h=scores["history"]
    gates=dict(brierOverNative=intervals[0][0]>0,brierOverGeometry=intervals[1][0]>0,
               exposedTurns=positive>=12,interventionGames=h["affectedGames"]>=4,
               netRescues=h["rescued"]>h["introduced"],
               opponentControls=all(v["rescued"]>=v["introduced"] for v in styles.values()))
    return dict(games=len(records),turns=sum(g["turns"] for g in records),proposals=sum(g["proposals"] for g in records),
                exposedTurns=positive,scores=scores,historyPerOpponent=styles,perFamily95=intervals,
                intervalOrder=["native minus history Brier","geometry minus history Brier","net history rescues per game"],
                gates=gates,passed=all(gates.values()),gameData=records)


def main(stage):
    plan=read(PROTOCOL)
    out=ROOT/plan["output"]
    if stage=="fit":
        out.mkdir(exist_ok=True)
        assert not any(out.iterdir()), "Existing fit evidence must be preserved"
        games=load(plan["training"])
        models={name:fit(games,n) for name,n in (("geometry",len(GEOMETRY)),("history",len(GEOMETRY+HISTORY)))}
        save(out/"model.json",models)
        save(out/"training.json",dict(games=len(games),turns=sum(len(g["rows"]) for g in games),
              traces=[dict(id=g["id"],study=g["study"],trace=g["trace"],replay=g["replay"],seed=g["seed"]) for g in games],
              protocol=sha(PROTOCOL), source=sha(Path(__file__)),predictor=sha(Path(__file__).with_name("predict.py")),
              model=sha(out/"model.json")))
        del games
        stage="diagnostic"
    train=read(out/"training.json")
    assert (train["protocol"],train["source"],train["predictor"],train["model"])==(
        sha(PROTOCOL),sha(Path(__file__)),sha(Path(__file__).with_name("predict.py")),sha(out/"model.json"))
    games=load(plan[stage])
    assert not set(x["seed"] for x in train["traces"]) & {g["seed"] for g in games}
    report=evaluate(games,read(out/"model.json"))
    save(out/(stage+".json"),report)
    print(json.dumps({k:v for k,v in report.items() if k!="gameData"}),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("fit","prospective"))
    args=parser.parse_args()
    with compute_slot("private action danger "+args.stage):
        main(args.stage)
