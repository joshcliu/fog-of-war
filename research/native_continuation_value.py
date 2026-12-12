"""Predict continuation points after a move in a simulated world under a named defender."""
from collections import Counter
import numpy as np
import chess
from referee import observation, outcome, position_key
from research.observation_planner import legal


def evaluate_actions(board, moves, side, engine, history=None):
    if board.turn!=side:
        raise ValueError("Actor to move does not match world")
    legal_set=legal(board)
    if not set(moves)<=set(legal_set):
        raise ValueError("Action unavailable in sampled world")
    actions=[chess.Move.from_uci(a) for a in moves]
    children=[]
    for action in actions:
        child=board.copy(stack=False)
        child.push(action)
        children.append(child)
    static=engine.children(board,actions,children)
    result={}
    for a,child,raw in zip(moves,children,static,strict=True):
        reps=Counter({position_key(board):1}) if history is None else history.copy()
        reps[position_key(child)]+=1
        term=outcome(child,reps)
        exact=None if term is None else (.5 if term[0]=="1/2-1/2" else float((term[0]=="1-0")==side))
        features=[raw if side else -raw]
        views={actor:observation(child,actor) for actor in (side,not side)}
        for owner in (side,not side):
            other=views[not owner]
            for kind in chess.PIECE_TYPES:
                pieces=child.pieces(kind,owner)
                for half in (False,True):
                    squares=[sq for sq in pieces if ((chess.square_rank(sq)>=4)==side)==half]
                    features.extend([len(squares),sum(other[sq]!="?" for sq in squares)])
        features.extend(sum(c!="?" for c in views[actor])/64 for actor in (side,not side))
        result[a]=dict(features=features,exact=exact)
    return result


def inputs(record,opponent,full):
    static,*spatial=record["features"]
    return [1.,float(opponent=="misty-resolve"),static]+(spatial if full else [])


def fit(rows,full):
    # Every opening family has equal mass. Families split it across parent, defender and action.
    X=np.array([inputs(r["board"],r["opponent"],full) for r in rows])
    y=np.array([r["points"] for r in rows])
    w=np.array([r["weight"] for r in rows])
    assert abs(w.sum()-1.)<1e-8
    mean=w@X
    std=np.sqrt(w@((X-mean)**2))
    mean[0]=0.;std[0]=1.
    std[std<1e-8]=1.
    X=(X-mean)/std
    groups={}
    for i,r in enumerate(rows):
        groups.setdefault((r["parent"],r["opponent"]),[]).append(i)
    # Known terminal outcomes are fixed in both absolute and relative errors.
    fixed=np.array([0. if r["board"]["exact"] is None else r["board"]["exact"] for r in rows])
    Xfit=X.copy()
    terminal=np.array([r["board"]["exact"] is not None for r in rows])
    Xfit[terminal]=0.
    target=y-fixed
    Xc=Xfit.copy();yc=target.copy()
    for idx in groups.values():
        Xc[idx]-=Xfit[idx].mean(axis=0);yc[idx]-=target[idx].mean()
    penalty=np.eye(X.shape[1])*.03
    penalty[0,0]=0.
    lhs=Xfit.T@(w[:,None]*Xfit)+Xc.T@(w[:,None]*Xc)+penalty
    rhs=Xfit.T@(w*target)+Xc.T@(w*yc)
    weights=np.linalg.solve(lhs,rhs)
    if not np.isfinite(weights).all():raise ValueError("Nonfinite continuation model")
    return dict(full=full,mean=mean.tolist(),scale=std.tolist(),coefficients=weights.tolist())


def predict(model,record,opponent):
    if record["exact"] is not None:
        return record["exact"]
    x=(np.array(inputs(record,opponent,model["full"]))-model["mean"])/model["scale"]
    return float(np.clip(x@model["coefficients"],0.,1.))
