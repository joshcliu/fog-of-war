"""Estimate how often Fogitos misses an existing king threat in a hypothetical world."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee
from benchmarks.obscuro_transfer.study import audit_frames

FEATURES=("unsafeFraction","safeKingFraction","logLegal","edge","attackers","hiddenFraction","minDistance","visibility")


def measure_world(board):
    side=board.turn
    k=board.king(side)
    attackers=list(board.attackers(not side,k))
    if not attackers:
        return None
    view=referee.observation(board,side)
    n=safe=king_moves=king_safe=0
    for m in referee.fow_moves(board):
        board.push(m)
        avoids=not board.is_attacked_by(not side,board.king(side))
        board.pop()
        n+=1; safe+=avoids; king_moves+=m.from_square==k
        king_safe+=int(avoids and m.from_square==k)
    edge=int(chess.square_file(k) in (0,7) or chess.square_rank(k) in (0,7))
    return dict(unsafeFraction=1-safe/n,safeKingFraction=king_safe/max(1,king_moves),logLegal=np.log1p(n),
                edge=edge,attackers=len(attackers),hiddenFraction=sum(view[s]=="?" for s in attackers)/len(attackers),
                minDistance=min(chess.square_distance(s,k) for s in attackers),visibility=(64-view.count("?"))/64)


def extract(path):
    out=[]
    for folder in sorted(path.glob("*-reserve")):
        spec=json.loads((folder/"spec.json").read_text())
        receipt=json.loads((folder/"receipt.json").read_text())
        side=spec["color"]=="white"
        cmd=receipt["commands"][int(not side)]
        assert receipt["clock"]==[180,2] and cmd[cmd.index("--role")+1]=="candidate"
        assert cmd[cmd.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
        with gzip.open(folder/"replay.json.gz","rt") as f:game=json.load(f)
        audit_frames(game,800)
        frames=game["frames"]
        opening=hashlib.sha256(" ".join(f["move"] for f in frames[1:9]).encode()).hexdigest()
        b=referee.FowBoard()
        cases=[]
        for after in frames[1:]:
            start=after["ply"]-1
            x=measure_world(b) if b.turn==side and start>=8 else None
            b.push(b.parse_uci(after["move"]))
            if x is not None:
                missed=int(b.is_attacked_by(not side,b.king(side)))
                assert not missed or (after==frames[-1] and game["reason"]=="King capturable")
                cases.append(dict(features=x,failed=missed,ply=start))
        out.append(dict(id=spec["id"],opponent=spec["opponent"],opening=opening,cases=cases,
                        end=game["reason"],result=game["result"],early=len(frames)<=8))
    assert len(out)==72
    return out


def sigmoid(values):
    return 1/(1+np.exp(-np.clip(values,-40,40)))


def fit(rows,features):
    x=np.array([[r["features"][k] for k in features] for r in rows])
    y=np.array([r["failed"] for r in rows])
    sizes=Counter(r["opening"] for r in rows)
    weights=np.array([1/sizes[r["opening"]] for r in rows])
    mean=np.average(x,axis=0,weights=weights)
    scale=np.sqrt(np.average((x-mean)**2,axis=0,weights=weights))
    scale[scale<1e-8]=1.
    design=np.column_stack([np.ones(len(y)),(x-mean)/scale])
    coef=np.zeros(design.shape[1])
    penalty=np.diag([0.]+[1.]*len(features))
    for _ in range(80):
        probability=sigmoid(design@coef)
        gradient=design.T@(weights*(y-probability))-penalty@coef
        hessian=(design.T*(weights*probability*(1-probability)))@design+penalty
        step=np.linalg.solve(hessian,gradient)
        coef+=step
        if max(abs(step))<1e-9:break
    assert np.isfinite(coef).all() and max(abs(step))<1e-8
    return dict(features=list(features),intercept=float(coef[0]-mean@(coef[1:]/scale)),weights=list(coef[1:]/scale))


def predict(model,row):
    return float(sigmoid(model["intercept"]+sum(w*row[k] for w,k in zip(model["weights"],model["features"],strict=True))))


def run(plan):
    out=ROOT/plan["output"]
    if out.exists():raise FileExistsError(out)
    training=extract(ROOT/plan["training"])
    validation=extract(ROOT/plan["evaluation"])
    permitted=[g for g in training if g["opponent"] in plan["fitOpponents"]]
    train_groups={g["opening"] for g in permitted}
    rows=[dict(r,opening=g["opening"]) for g in permitted for r in g["cases"] if r["features"]["unsafeFraction"]<1]
    models={name:fit(rows,cols) for name,cols in (("constant",()),("calibrated",FEATURES[:1]),("full",FEATURES))}
    scores={}
    for style in (*plan["fitOpponents"],plan["withheldOpponent"]):
        games=[g for g in validation if g["opponent"]==style and g["opening"] not in train_groups]
        per_opening=defaultdict(list)
        forced=total=failures=0
        for game in games:
            for case in game["cases"]:
                x,y=case["features"],case["failed"]
                predictions={name:predict(model,x) for name,model in models.items()}
                predictions["uniform"]=x["unsafeFraction"]
                if x["unsafeFraction"]==1:
                    assert y==1
                    predictions=dict.fromkeys(predictions,1.)
                    forced+=1
                else:
                    per_opening[game["opening"]].append([(predictions[k]-y)**2 for k in ("constant","uniform","calibrated","full")])
                case["predictions"]=predictions;total+=1;failures+=y
        if not per_opening:
            scores[style]=dict(games=len(games),threats=total,forced=forced,passed=False)
            continue
        by_opening=np.array([np.mean(v,axis=0) for v in per_opening.values()])
        gains=by_opening[:,:3]-by_opening[:,3,None]
        rng=np.random.default_rng(1811496100)
        indices=rng.integers(len(gains),size=(8000,len(gains)))
        # Simultaneous one-sided 95% Bonferroni intervals for three comparisons.
        lower=np.quantile(gains[indices].mean(axis=1),.05/3,axis=0)
        numeric=total-forced>=30 and len(by_opening)>=12 and min(gains.mean(axis=0))>=.01 and min(lower)>0
        scores[style]=dict(games=len(games),assigned=24,zeroExposureGames=sum(not g["cases"] for g in games),
                    threats=total,nonforced=total-forced,forced=forced,failedResponses=failures,openings=len(by_opening),
                    brier=dict(zip(("constant","uniform","calibrated","full"),by_opening.mean(axis=0))),
                    lowerGains=list(lower),passed=bool(numeric))
    report=dict(trainingGames=len(permitted),trainingOpenings=len(train_groups),trainingNonforced=len(rows),
        models=models,byOpponent=scores,withheldStyle=plan["withheldOpponent"],validation=validation,
        retrospective=True,inputs={s:str(plan[s]) for s in ("training","evaluation")})
    with out.open("x") as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k in ("trainingNonforced","byOpponent")}))


if __name__=="__main__":
    run(json.loads(Path(sys.argv[1]).read_text()))
