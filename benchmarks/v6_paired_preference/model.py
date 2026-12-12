"""Small paired-return predictor. All playing inputs come from the focal search."""
from collections import defaultdict
from math import isfinite, log1p, sqrt
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import chess
import referee

VALUE=(0,1,3,3,5,9,0)
BASE=("exposed","capture","pressure","reveal","hanging","mobility","approach")
NAMES=tuple("mean_"+k for k in BASE)+tuple("spread_"+k for k in BASE)+("search_gap","ply","effective_worlds")

def samples(roots):
    grouped=defaultdict(float)
    for fen,weight in roots:
        if not isfinite(weight) or weight<0:raise ValueError("invalid private root weight")
        grouped[fen]+=weight
    total=sum(grouped.values())
    if not total:raise ValueError("no current root reach")
    items=sorted((fen,mass/total) for fen,mass in grouped.items() if mass>0)
    effective=1/sum(m*m for _,m in items)
    if len(items)<=12:return items,effective
    selected=defaultdict(float)
    j=0
    cumulative=items[0][1]
    for i in range(12):
        quantile=(i+.5)/12
        while cumulative<quantile and j+1<len(items):
            j+=1
            cumulative+=items[j][1]
        selected[items[j][0]]+=1/12
    return list(selected.items()),effective

def describe(b,action,view):
    side=b.turn
    m=chess.Move.from_uci(action)
    if m not in referee.fow_moves(b):raise ValueError("action illegal in private root")
    capture=1 if b.is_en_passant(m) else VALUE[b.piece_type_at(m.to_square) or 0]
    if m.promotion:capture+=VALUE[m.promotion]-1
    child=b.copy(stack=False)
    child.push(m)
    king=child.king(side);enemy=child.king(not side)
    if king is None or enemy is None:raise ValueError("unexpected terminal root action")
    exposed=child.is_attacked_by(not side,king)
    pressure=sum(child.is_attacked_by(side,sq) for sq in chess.SquareSet(chess.BB_KING_ATTACKS[enemy]))
    sight=referee.observation(child,side)
    reveal=sum(x=="?" and y!="?" for x,y in zip(view,sight))
    available=[]
    for reply in referee.fow_moves(child):
        points=1 if child.is_en_passant(reply) else VALUE[child.piece_type_at(reply.to_square) or 0]
        available.append(points)
    mobility=sum(not (child.occupied_co[side]&chess.BB_SQUARES[sq]) and not child.is_attacked_by(not side,sq)
                 for sq in chess.SquareSet(chess.BB_KING_ATTACKS[king]))
    approach=chess.square_distance(m.from_square,enemy)-chess.square_distance(m.to_square,enemy)
    return [float(exposed),capture,pressure,reveal,max(available,default=0),mobility,approach]

def features(decision):
    row=decision["row"]
    selected,eff=samples(decision["weightedSearchRoots"])
    means=[0.]*len(BASE);second=[0.]*len(BASE)
    for fen,mass in selected:
        b=referee.FowBoard(fen)
        view=referee.observation(b,b.turn)
        a=describe(b,row["move"],view)
        other=describe(b,row["pairAlternative"],view)
        for i,(old,new) in enumerate(zip(a,other)):
            diff=new-old
            means[i]+=mass*diff
            second[i]+=mass*diff*diff
    spread=[sqrt(max(0.,s-m*m)) for s,m in zip(second,means)]
    return means+spread+[row["pairOtherUtility"]-row["pairNativeUtility"],decision["ply"],log1p(eff)]

def fit(examples):
    # Each example supplies features, its mean paired return and its opening weight.
    n=len(NAMES)
    mass=sum(w for _,_,w in examples)
    means=[sum(w*x[i] for x,y,w in examples)/mass for i in range(n)]
    scales=[sqrt(sum(w*(x[i]-m)**2 for x,y,w in examples)/mass) or 1. for i,m in enumerate(means)]
    intercept=sum(w*y for _,y,w in examples)/mass
    matrix=[[float(i==j)*.10 for j in range(n)]+[0.] for i in range(n)]
    for x,y,w in examples:
        z=[(v-m)/s for v,m,s in zip(x,means,scales)]
        for i,zi in enumerate(z):
            for j,zj in enumerate(z):matrix[i][j]+=w*zi*zj/mass
            matrix[i][-1]+=w*zi*(y-intercept)/mass
    for i in range(n):
        pivot=matrix[i][i]
        assert pivot>0
        matrix[i]=[v/pivot for v in matrix[i]]
        for j in range(n):
            if i!=j:
                coeff=matrix[j][i]
                matrix[j]=[v-coeff*u for v,u in zip(matrix[j],matrix[i])]
    return dict(features=NAMES,mean=means,scale=scales,intercept=intercept,coef=[row[-1] for row in matrix],threshold=.05)

def predict(weights,x):
    return weights["intercept"]+sum(b*(v-m)/s for b,v,m,s in
                                    zip(weights["coef"],x,weights["mean"],weights["scale"],strict=True))

