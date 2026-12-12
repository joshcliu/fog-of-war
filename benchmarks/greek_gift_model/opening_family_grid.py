"""Audit assigned opening plans on the archived v6 4-by-4 grid."""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
from statistics import mean, median

import chess
import numpy as np

from benchmarks.greek_gift_model.opening_family_values import (
    ROOT, OUT, compute_slot, engine_scores, json, read, write,
)

GRID = ROOT/"results/sketch5-v6-opening-population-2026-11-19-v1"

def positions(frames):
    board = chess.Board()
    observed = {}
    for ply, frame in enumerate(frames[1:13], 1):
        move = chess.Move.from_uci(frame["move"])
        if move not in board.legal_moves:
            break
        board.push(move)
        if ply in (4,12):
            assert "".join(p.symbol() if (p:=board.piece_at(sq)) else "-" for sq in chess.SQUARES) == frame["board"]
            observed[ply] = board.fen()
    return observed

def run():
    games = []
    for stage in ("train","validation"):
        for path in sorted((GRID/stage).glob("*/game.json")):
            g = read(path)
            with gzip.open(path.parent/"replay.json.gz") as f:
                replay = json.load(f)
            assert g["color"]=="white" and g["ok"]
            assert g["points"] == {"1-0":1,"0-1":0,"1/2-1/2":.5}[replay["result"]]
            games.append(dict(stage=stage, seed=g["seed"], white=g["arm"], black=g["opponent"],
                              id=g["id"], points=g["points"], positions=positions(replay["frames"])))
    assert len(games)==len({(g["stage"],g["seed"],g["white"],g["black"]) for g in games})==384
    cached=read(OUT/"positions.json")
    todo=sorted({f for g in games for f in g["positions"].values()}-cached.keys())
    with ProcessPoolExecutor(max_workers=4) as pool:
        for d in pool.map(engine_scores,[todo[i::4] for i in range(4)]):
            cached.update(d)
    res=[]
    rng=np.random.default_rng(226611)
    for stage in ("train","validation"):
        for side,oth in (("white","black"),("black","white")):
            pairs=defaultdict(dict)
            sign=1 if side=="white" else -1
            for g in games:
                if g["stage"]==stage:
                    pairs[g["seed"],g[oth]][g[side]]=g
            assert len(pairs)==48 and all(len(arms)==4 for arms in pairs.values())
            for policy in sorted(next(iter(pairs.values()))):
                grouped=defaultdict(list)
                outcomes=[]
                for (seed,opponent),arms in pairs.items():
                    a,b=arms[policy],arms["reserve"]
                    points = a["points"] if side=="white" else 1-a["points"]
                    outcome=dict(seed=seed,opponent=opponent,points=points,gain=sign*(a["points"]-b["points"]))
                    for ply in (4,12):
                        left=a["positions"].get(ply)
                        right=b["positions"].get(ply)
                        if left and right:
                            outcome[ply]=sign*(cached[left]-cached[right])
                    outcomes.append(outcome)
                    grouped[seed].append(outcome["gain"])
                gains=np.array([mean(v) for v in grouped.values()])
                assert len(gains)==12 and all(len(v)==4 for v in grouped.values())
                interval=np.quantile(rng.choice(gains,(10000,len(gains))).mean(axis=1),[.025,.975])
                res.append(dict(stage=stage,side=side,policy=policy,games=len(outcomes),
                                points=sum(x["points"] for x in outcomes),gain=mean(gains),interval=interval.tolist(),
                                opponentGains={o:mean(x["gain"] for x in outcomes if x["opponent"]==o)
                                               for o in sorted({x["opponent"] for x in outcomes})},
                                cp={ply:dict(n=sum(ply in x for x in outcomes),
                                             medianDelta=median(x[ply] for x in outcomes if ply in x)) for ply in (4,12)}))
    write(OUT/"assigned-grid.json",dict(games=len(games),stageSize=192,rows=res))
    write(OUT/"assigned-games.json",games)
    write(OUT/"assigned-evaluations.json",{fen:cached[fen] for fen in sorted({f for g in games for f in g["positions"].values()})})

if __name__=="__main__":
    with compute_slot("rescore assigned multi-opponent opening grid"):
        run()

