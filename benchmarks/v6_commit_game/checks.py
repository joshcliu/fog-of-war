"""Tiny imperfect-information games with independently enumerated opponent plans."""
from io import StringIO
from itertools import product
import numpy as np
from solver import Game, solve


def fixture(disclose=False,offpath=False,deep=False):
    players = [1,0]
    if disclose:
        players.append(0)
    other = len(players)
    if offpath:
        players.append(1)
    if deep:
        # Additional independent opponent decision after an own continuation.
        own_again = len(players)
        players += [1,0,0]
    nodes = []
    def leaf(v):
        nodes.append((float(v),None,[]))
        return len(nodes)-1
    def info(i,children):
        nodes.append((0.,i,children))
        return len(nodes)-1
    def endpoint(v, previous):
        if not deep:
            return leaf(v)
        replies=[info(own_again+1+previous,[leaf(v+.1*i),leaf(v-.3*i)]) for i in (0,1)]
        return info(own_again,replies)
    def opp(i,vs):
        return info(i,[endpoint(v,j) for j,v in enumerate(vs)])
    first = info(0,[opp(1,[1,-1]),opp(2 if disclose else 1,[-1,1])])
    roots=[(first,1.)]
    if offpath:
        second=info(other,[opp(1,[.5,-.5]),opp(1,[.5,-.5])])
        roots=[(first,.6),(second,.4)]
    lines=[f"RC1FRONTIER1 1 {len(players)} {len(nodes)} 1 0 1"]
    for who in players:
        lines.append(f"{who} 2 a b 10 0 0 0 0 0.5 0.5")
    for value,i,ch in nodes:
        lines.append(f"{value} 0" if i is None else f"{value} 2 {i} {ch[0]} {ch[1]}")
    lines.append("0 1 1 "+str(len(roots))+" "+" ".join(f"{i} {p}" for i,p in roots)+" 0 0 0 0 0 .5 .5")
    lines.append("0 0 0 1")
    game=Game(StringIO("\n".join(lines)+"\n"))

    def brute(x):
        opponent_ids=[i for i,p in enumerate(players) if p==0]
        def evaluate(plan):
            def value(idx):
                v,i,ch=nodes[idx]
                if i is None:return v
                if i in plan:return value(ch[plan[i]])
                p = x if i==0 else .5
                return p*value(ch[0])+(1-p)*value(ch[1])
            return sum(m*value(r) for r,m in roots)
        return min(evaluate(dict(zip(opponent_ids,a))) for a in product((0,1),repeat=len(opponent_ids)))
    return game,brute


def check():
    count=0
    for disclose,offpath,deep in product((False,True),repeat=3):
        # An opponent who previously learned our choice remembers it at later nodes.
        # The shared deeper fixture models only the undisclosed case.
        if disclose and deep:continue
        g,brute=fixture(disclose,offpath,deep)
        for x in (0.,.25,.5,.625,1.):
            v,_=g.assess([x,1-x])
            assert np.isclose(v,brute(x)),(x,v,brute(x))
            count+=1
        mix,cert=solve(g,[1.,0.])
        assert cert["certified"] and abs(cert["lower"]-brute(mix[0]))<1e-8
        grid=max(brute(x) for x in np.linspace(0,1,101))
        assert grid-.0001<=cert["lower"]<=grid+.02
        if not disclose and not offpath and not deep:
            np.testing.assert_allclose(mix,[.5,.5])
        if disclose and not offpath and not deep:
            assert abs(cert["lower"]+1)<1e-8
        if offpath and not disclose and not deep:
            np.testing.assert_allclose(mix,[1/3,2/3])
    return count
