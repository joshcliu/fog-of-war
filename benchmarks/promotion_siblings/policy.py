"""A private promotion-type prior, conditional on matching four root positions."""
from collections import defaultdict

TYPES = "qrbn"


def weights(states, types, distribution, white, view):
    """states contain complete board text plus turn/castling/ep, in the solver's original order."""
    rank = range(8) if white else range(56,64)
    indices = defaultdict(lambda:defaultdict(list))
    for i,(board,fields) in enumerate(states):
        for sq in rank:
            if view[sq]!="?":
                continue
            symbol = board[sq]
            if symbol.lower() not in TYPES or symbol.isupper()==white:
                continue
            context = (sq, fields, board[:sq], board[sq+1:])
            indices[context][symbol.lower()].append(i)
    quartets=[(k[0],{p:ids[0] for p,ids in group.items()}) for k,group in indices.items()
              if set(group)==set(types) and all(len(ids)==1 for ids in group.values())]
    memberships=defaultdict(int)
    for _,group in quartets:
        for i in group.values():
            memberships[i]+=1
    adjusted=[1.]*len(states)
    active=set()
    for sq,group in quartets:
        if any(memberships[i]>1 for i in group.values()):
            continue
        for p,i in group.items():
            adjusted[i] = .5 + 2*distribution[p]
        active.add(sq)
    assert abs(sum(adjusted)-len(states))<1e-8
    return adjusted,sorted(active)


def world(fen):
    fields=fen.split()
    ranks=fields[0].split("/")
    board="".join("".join("-"*int(c) if c.isdigit() else c for c in rank) for rank in reversed(ranks))
    assert len(board)==64
    return board,tuple(fields[1:4])
