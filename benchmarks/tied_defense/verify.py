"""Check the native private policy against an independent expansion with the official referee."""
from collections import Counter, defaultdict
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome
from benchmarks.threat_reply.private_priority import model
from benchmarks.tied_defense.study import fit, immediate


def key(m):
    return m.from_square + 64*m.to_square + 4096*(m.promotion or 0)


def value(board,side):
    hit=outcome(board,Counter())
    if hit is None:
        return None
    return float(hit[0] != ("0-1" if side else "1-0"))


def branches(fen,side,uci):
    board=FowBoard(fen)
    move=chess.Move.from_uci(uci)
    assert move in fow_moves(board)
    board.push(move)
    ending=value(board,side)
    if ending is not None:
        return [(None,ending,1.,1.,None)]
    first=observation(board,side)
    menu=sorted(fow_moves(board),key=key)
    probs=model().probabilities(observation(board,not side),not side,[key(m) for m in menu])
    paths=[]
    for reply,p in zip(menu,probs,strict=True):
        board.push(reply)
        ending=value(board,side)
        if ending is not None:
            paths.append((None,ending,p,1/len(menu),None))
        else:
            view=observation(board,side)
            actions=sorted(fow_moves(board),key=key)
            values={}
            for action in actions:
                board.push(action)
                values[key(action)]=float(value(board,side)!=0)
                board.pop()
            paths.append(((first,view),values,p,1/len(menu),tuple(key(m) for m in actions)))
        board.pop()
    return paths


def oracle(roots,side,uci,test):
    groups=defaultdict(list)
    total=sum(roots.values())
    direct=shared=optimal=0.
    for fen,w in roots.items():
        w/=total
        after=FowBoard(fen);after.push_uci(uci)
        direct+=w*(value(after,side)!=0)
        for obs,v,p,_,_ in branches(fen,side,uci):
            if obs is None:
                shared+=w*p*v;optimal+=w*p*v
            else:
                groups[obs].append((w*p,v))
                optimal+=w*p*max(v.values())
    choices={}
    for obs,items in groups.items():
        menu=set.intersection(*(set(v) for _,v in items))
        weights={m:sum(p*v[m] for p,v in items) for m in menu}
        tol=1e-12*sum(p for p,_ in items)
        choices[obs]=min(m for m in menu if max(weights.values())-weights[m]<=tol)
        shared+=weights[choices[obs]]
    result=[direct,shared,optimal,len(groups),0.,0.,0.,0.,0.,0.]
    for obs,v,p,q,menu in branches(test,side,uci):
        if obs is None:
            survival=v
        else:
            result[8]+=p;result[9]+=q
            if obs in choices:
                chosen=choices[obs];result[6]+=p;result[7]+=q
            else:
                probs=model().probabilities(obs[1],side,menu)
                chosen=menu[np.argmax(probs)]
            survival=v[chosen]
        result[4]+=p*survival;result[5]+=q*survival
    return result


def fixtures():
    positions=[
        (["7k/8/8/8/8/8/1P6/K7 w - - 0 1","6k1/8/8/8/8/8/1P6/K7 w - - 0 1"],"b2b3","5k2/8/8/8/8/8/1P6/K7 w - - 0 1"),
        (["5k2/8/6P1/8/8/8/8/K7 b - - 0 1","5k2/8/7P/8/8/8/8/K7 b - - 0 1"],"f8f7","5k2/8/6P1/8/8/8/8/K7 b - - 0 1"),
        (["4k2r/8/8/8/8/8/P7/1K6 w - - 0 1","r3k3/8/8/8/8/8/P7/1K6 w - - 0 1"],"a2a3","3rk3/8/8/8/8/8/P7/1K6 w - - 0 1"),
    ]
    details=[]
    for fens,uci,test in positions:
        roots={f:i+1 for i,f in enumerate(fens)}
        side=FowBoard(test).turn;view=observation(FowBoard(test),side)
        menu=sorted(m.uci() for m in fow_moves(FowBoard(test)))
        accepted,counts=immediate(roots,view,side,menu)
        assert accepted==roots
        for name in menu:
            bad=0
            for fen,n in roots.items():
                b=FowBoard(fen);b.push_uci(name);bad+=n*(value(b,side)==0)
            assert counts[name]==bad
        expected=oracle(roots,side,uci,test);native=fit(roots,side,uci,test)
        np.testing.assert_allclose(expected,native,rtol=0,atol=2e-9)
        details.append(dict(move=uci,rootDraws=sum(roots.values()),distinct=len(roots),values=native))
    return details
