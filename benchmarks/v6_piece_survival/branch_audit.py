"""Post-selection audit of six-ply material returns on the actual cloned branches."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
import referee
from benchmarks.v6_piece_survival import model, study
from benchmarks.v6_trajectory_value.study import FORK


def child_forecasts(board,move,forecast):
    child=board.copy(stack=False)
    child.push(child.parse_uci(move))
    if referee.outcome(child,Counter()):
        return None
    private=[referee.observation(child,s) for s in (False,True)]
    return forecast.balance(model.features(child,private))*(1 if board.turn else -1)


def expected(worlds,action,forecast):
    # Material has no six-ply label in a terminal hypothesis. Keep its weight in the receipt.
    prediction=np.zeros(3)
    mass=0.
    for board,weight in worlds:
        values=child_forecasts(board,action,forecast)
        if values is not None:
            prediction+=values*weight
            mass+=weight
    return (prediction/mass).tolist() if mass>0 else None, mass


def retained(parent,frames,side):
    if len(frames)<7:
        return None
    board=parent.copy(stack=False)
    board.push(board.parse_uci(frames[0]["move"]))
    ids={s:s for s in chess.scan_forward(board.occupied)}
    price={s:model.PRICE[board.piece_type_at(s)]*(1 if board.color_at(s)==side else -1)
           for s in ids if board.piece_type_at(s)!=chess.KING}
    for f in frames[1:7]:
        model.advance(board,ids,board.parse_uci(f["move"]))
    return sum(price.get(i,0) for i in ids.values())


def inspect(key,private,decision,forecast):
    folder=FORK/"pilot"/key
    prefix=study.gz(folder/"prefix.json.gz")["frames"]
    base=referee.FowBoard()
    for f in prefix[1:]:
        base.push(base.parse_uci(f["move"]))
    side=base.turn
    seen=referee.observation(base,side)
    assert prefix[-1]["white" if side else "black"]==seen
    sampled,_=study.samples(private["data"]["weightedSearchRoots"])
    worlds=[(referee.FowBoard(fen),w) for fen,w in sampled]
    assert all(referee.observation(b,side)==seen and b.turn==side for b,_ in worlds)
    pred=[expected(worlds,m,forecast) for m in decision["moves"]]
    truth=[expected([(base,1.)],m,forecast) for m in decision["moves"]]
    pairs=[]
    for rep in range(4):
        values=[]; points=[]
        for i,arm in enumerate(("a","b")):
            g=study.gz(folder/f"r{rep}-{arm}.json.gz")
            frames=g["frames"]
            assert frames[:len(prefix)]==prefix and frames[len(prefix)]["move"]==decision["moves"][i]
            values.append(retained(base,frames[len(prefix):],side))
            points.append((1+study.TARGET[g["outcome"]["result"]]*(1 if side else -1))/2)
        pairs.append(dict(retained=values,points=points))
    return dict(id=key,focalWhite=side,moves=decision["moves"],piece=[base.piece_at(chess.Move.from_uci(m).from_square).symbol()
                   for m in decision["moves"]], private=pred,postgameTruth=truth,branches=pairs,switch=decision["switches"]["survival"])


def main():
    forecasts=json.loads((study.OUT/"model.json").read_bytes())
    evaluator=model.Forecast([np.asarray(w) for w in forecasts["weights"]])
    sealed=json.loads((study.OUT/"sealed-choices.json").read_bytes())
    forks=study.collect_private_forks()
    cases=[inspect(key,forks[key],d,evaluator) for key,d in sealed.items()]
    assert len(cases)==30
    gains=[]; details=[]; n=0
    for c in cases:
        pairs=[p["retained"] for p in c["branches"] if None not in p["retained"]]
        n+=len(pairs)
        if not pairs or any(a is None for k in ("private","postgameTruth") for a,mass in c[k]):
            continue
        observed=float(np.mean([b-a for a,b in pairs]))
        comparisons={k:np.subtract(c[k][1][0],c[k][0][0]) for k in ("private","postgameTruth")}
        for k,v in comparisons.items():
            assert np.isfinite(v).all()
        terminal=float(np.mean([x["points"][1]-x["points"][0] for x in c["branches"]]))
        details.append(dict(id=c["id"],observedMaterialDelta=observed,observedPointsDelta=terminal,
                            pairs=len(pairs),predicted={k:v.tolist() for k,v in comparisons.items()}))
        gains.append((observed,terminal,comparisons))
    mse={k:np.mean([(v[k]-y)**2 for y,_,v in gains],axis=0).tolist() for k in ("private","postgameTruth")}
    pos=[row for row in details if row["observedMaterialDelta"]>0]
    neg=[row for row in details if row["observedMaterialDelta"]<0]
    study.save("branch-material-audit.json",dict(seal=study.sha(study.OUT/"sealed-choices.json"),cases=cases,
                details=details,usablePairs=n,originsGraded=len(details),deltaMSE=mse,positiveMaterial=len(pos),
                negativeMaterial=len(neg),terminalGainGivenMaterialGain=float(np.mean([r["observedPointsDelta"] for r in pos])) if pos else None,
                terminalGainGivenMaterialLoss=float(np.mean([r["observedPointsDelta"] for r in neg])) if neg else None))
    print(len(details),n,mse)


if __name__=="__main__":
    with study.compute_slot("Audit the six-ply material model on cloned continuations"):
        main()
