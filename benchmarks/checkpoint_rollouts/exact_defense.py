"""A mixed defense on the native search's fully enumerated small private belief."""
import math
import numpy as np
from referee import FowBoard, fow_moves, observation


def equilibrium(payoff):
    """Time-averaged regret matching for the row maximizer and column minimizer."""
    a=np.array(payoff,dtype=float)
    rows,cols=a.shape
    rr,rc=np.zeros(rows),np.zeros(cols)
    sum_p,sum_q=np.zeros(rows),np.zeros(cols)
    for _ in range(256):
        p=np.maximum(rr,0.)
        q=np.maximum(rc,0.)
        p=p/p.sum() if p.any() else np.full(rows,1./rows)
        q=q/q.sum() if q.any() else np.full(cols,1./cols)
        sum_p+=p
        sum_q+=q
        vals=a@q
        against=p@a
        expected=p@vals
        rr+=vals-expected
        rc+=expected-against
    p,q=sum_p/256,sum_q/256
    return p.tolist(),float((p@a).min()),float((a@q).max())


def propose(row,view,menu,side,*,extra_world=False):
    if row.get("source")!="search" or row.get("error") or not 1<=row["ply"]<=20:
        return None
    g=row.get("kingGuard") or {}
    snap=row.get("snapshot") or {}
    if (not g.get("completed") or snap.get("coverage")!="exact" or row.get("truncated")
            or row.get("droppedContinuations") or (row["endpoint"],row["digest"])!=(g["endpoint"],g["digest"])
            or (row["endpoint"],row["digest"])!=(snap["endpoint"],snap["digest"])):
        return None
    roots=sorted(set(row["roots"]))
    n=len(roots)
    current=row["move"]
    count,loss=g["counts"].get(current,(0,0))
    if not (2<=n<=32 and n==snap["size"]==row["currentWorlds"]==count==g["worlds"] and loss):
        return None
    opts=sorted(m for m,(seen,risk) in g["counts"].items() if seen==n and risk<=loss+int(extra_world)
                and m in menu and math.isfinite(g["values"].get(m,math.nan)))
    if current not in opts:
        return None
    vectors={m:[] for m in opts}
    for fen in roots:
        b=FowBoard(fen)
        if b.turn!=side or observation(b,side)!=view or {m.uci() for m in fow_moves(b)}!=menu:
            return None
        for m in opts:
            b.push_uci(m)
            king=b.king(side)
            live=king is not None and not b.is_attacked_by(not side,king)
            vectors[m].append(int(live))
            b.pop()
    reps={}
    for m in sorted(opts,key=lambda m:(m!=current,-g["values"][m],m)):
        v=tuple(vectors[m])
        if n-sum(v)!=g["counts"][m][1]:
            return None
        reps.setdefault(v,m)
    if len(reps)<2:
        return None
    matrix=list(reps)
    moves=list(reps.values())
    p,low,high=equilibrium(matrix)
    assert -1e-8<=low<=high+1e-8 and high<=1+1e-8 and abs(sum(p)-1)<1e-8
    if high-low>.06 or low-min(vectors[current])<.2:
        return None
    weight=1.
    if extra_world:
        excess=(sum(prob*g["counts"][m][1] for prob,m in zip(p,moves))-loss)/n
        if excess>.025:
            weight=.025/excess
            p=[x*weight+(1.-weight)*(m==current) for m,x in zip(moves,p)]
    final_low=min(sum(prob*v[j] for prob,v in zip(p,matrix)) for j in range(n))
    if final_low-min(vectors[current])<.2:
        return None
    return dict(moves=moves,probabilities=p,lower=final_low,solverLower=low,solverUpper=high,
                robustWeight=weight,worlds=n,original=current)
