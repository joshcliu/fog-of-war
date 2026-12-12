"""Fit a defender-private recapture policy, conditional on the opportunity existing."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json,math,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess,referee
from benchmarks.rc1_recapture_policy.enroll import LOCAL,costly
from benchmarks.rc1_exchange_value.first_lead import index,load
from benchmarks.rc1_view_forecast.study import order
from benchmarks.submission_composition.study import read,save,sha

PRICE=[0,1,3,3,5,9,12]
OUT=ROOT/"results"/LOCAL

def profitable_sequence(board, square, side, depth):
    """Material swing from optionally capturing again on the same square."""
    target=board.piece_type_at(square)
    if depth==0 or target is None: return 0
    best=0
    for origin in board.attackers(side,square):
        piece=board.piece_at(origin)
        options=(2,3,4,5) if piece.piece_type==1 and chess.square_rank(square) in (0,7) else (piece.piece_type,)
        for kind in options:
            child=board.copy()
            child.remove_piece_at(origin)
            child.set_piece_at(square,chess.Piece(kind,side))
            immediate=PRICE[target]+PRICE[kind]-PRICE[piece.piece_type]
            reply=0 if target==chess.KING else profitable_sequence(child,square,not side,depth-1)
            best=max(best,immediate-reply)
    return best

def features(view, defender, square):
    board=chess.BaseBoard(None)
    for sq,p in enumerate(view):
        if p not in "-?":board.set_piece_at(sq,chess.Piece.from_symbol(p))
    target=board.piece_at(square)
    if not target or target.color==defender:return None
    takers=list(board.attackers(defender,square))
    if not takers:return None
    alternatives=0
    for t in chess.scan_forward(board.occupied_co[not defender]&~chess.BB_SQUARES[square]):
        v=board.piece_type_at(t)
        if v!=chess.KING and board.is_attacked_by(defender,t):
            alternatives=max(alternatives,PRICE[v])
    return [1.,PRICE[target.piece_type]/5,min(PRICE[board.piece_type_at(o)] for o in takers)/5,
            len(takers)/3,profitable_sequence(board,square,defender,4)/5,alternatives/5]

def extract(r):
    path=ROOT/r["path"]; assert sha(path)==r["digest"]
    g=load(path);frames=g["frames"];side=("white","black")
    eligible=[]
    for ply in range(len(frames)-2):
        move=frames[ply+1]["move"];actor=side[ply%2];defender=side[1-ply%2]
        if not costly(frames[ply][actor],move):continue
        f=frames[ply+1];square=index(move[2:]);view=f[defender]
        x=features(view,defender=="white",square)
        if x is not None:
            reply=frames[ply+2]["move"]
            eligible.append(dict(ply=ply,view=view,side=defender,action=move,reply=reply,x=x,y=int(index(reply[2:4])==square)))
    subset=sorted(eligible,key=lambda e:order(LOCAL,"menu",r["game"],e["ply"]))[:8]
    return dict(game=r["game"],opening=r["group"],rows=subset)

def predict(x,beta):
    z=sum(a*b for a,b in zip(x,beta))
    return 1/(1+math.exp(-min(40.,max(-40.,z))))

def fit(examples,width):
    x=np.array([e["x"][:width] for g in examples for e in g["rows"]])
    y=np.array([e["y"] for g in examples for e in g["rows"]])
    weight=np.array([1/(len(examples)*len(g["rows"])) for g in examples for e in g["rows"]])
    penalty=np.diag([0.]+[.01]*(width-1));beta=np.zeros(width)
    for _ in range(50):
        probability=1/(1+np.exp(-x@beta))
        grad=x.T@(weight*(probability-y))+penalty@beta
        if abs(grad).max()<1e-10:return beta.tolist()
        hess=x.T@((weight*probability*(1-probability))[:,None]*x)+penalty
        beta-=np.linalg.solve(hess,grad)
    raise ValueError("optimization did not converge")

def regress():
    plan=read(ROOT/"benchmarks/plans"/(LOCAL+".json"))
    roster=read(ROOT/plan["publicRoster"]);public=[r for r in roster if r["panel"]=="top5"]
    with ProcessPoolExecutor(6) as pool:
        records=[r for r in pool.map(extract,public,chunksize=5) if r["rows"]]
    def held(g):return int(order(LOCAL,"opening",g["opening"]),16)%4==0
    train=[r for r in records if not held(r)];test=[r for r in records if held(r)]
    assert not {r["opening"] for r in train}&{r["opening"] for r in test}
    weights={k:fit(train,w) for k,w in (("simple",4),("full",6))}
    save(OUT/"model.json",dict(weights=weights,source=sha(Path(__file__)),
         trainingGames=len(train),trainingMenus=sum(len(r["rows"]) for r in train)))
    errors={}
    for key,coef in weights.items():
        scores=[np.mean([(predict(e["x"],coef)-e["y"])**2 for e in g["rows"]]) for g in test]
        errors[key]=float(np.mean(scores))
    save(OUT/"public-holdout.json",dict(scores=errors,games=len(test),menus=sum(len(g["rows"]) for g in test),
         actual=sum(e["y"] for g in test for e in g["rows"]),better=errors["full"]<errors["simple"]))
    save(OUT/"public-menus.json",records)
    print(json.dumps(read(OUT/"model.json")));print(errors,len(test))

if __name__=="__main__":regress()
