"""Compress a position sample by the private observations its legal actions can produce."""
from collections import Counter
import numpy as np
from referee import observation,outcome,position_key


def signal(board,side,counts):
    result=outcome(board, counts)
    return ("terminal", *result) if result else ("observe",observation(board,side))


def signature(board,menu):
    values=[]
    for a in menu:
        b=board.copy(stack=False)
        b.push_uci(a)
        counts=Counter([position_key(board),position_key(b)])
        values.append(signal(b,board.turn,counts))
    return tuple(values)


def representatives(signatures,k):
    """Greedily minimize mean distance to the nearest selected world, returning its mass."""
    if not 1<=k<=len(signatures) or not signatures[0]:
        raise ValueError("Invalid number of representative worlds or empty move menu")
    code={}
    rows=np.array([[code.setdefault(v,len(code)) for v in row] for row in signatures])
    # An entry counts actions that distinguish the worlds by our very next observation.
    distances=(rows[:,None,:]!=rows[None,:,:]).sum(axis=2)
    nearest=np.full(len(rows),rows.shape[1]+1)
    chosen=[]
    for _ in range(k):
        reductions=(nearest[:,None]-np.minimum(nearest[:,None],distances)).sum(axis=0)
        reductions[chosen]=-1
        take=int(np.argmax(reductions))
        chosen.append(take)
        nearest=np.minimum(nearest,distances[:,take])
    mapping=distances[:,chosen]==nearest[:,None]
    weights=(mapping/mapping.sum(1)[:,None]).mean(0)
    return list(zip(chosen,weights.tolist(),strict=True))
