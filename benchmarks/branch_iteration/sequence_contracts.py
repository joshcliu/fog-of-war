"""Check the sequence-form optimum against full pure-strategy enumeration on tiny games."""
import itertools
import numpy as np
from scipy.optimize import linprog

from research.two_sided_planner import Game, Policy


def matrix_value(A):
    rows, cols = A.shape
    result = linprog(np.r_[np.zeros(rows),-1],A_ub=np.column_stack((-A.T,np.ones(cols))),
                     b_ub=np.zeros(cols),A_eq=[[*np.ones(rows),0]],b_eq=[1],
                     bounds=[(0,None)]*rows+[(None,None)],method="highs",options={"threads":1})
    assert result.success
    return -result.fun


def run():
    rng = np.random.default_rng(134110199)
    worst = 0.
    examples = []
    for visible in (False,True):
        # Our root chooses a hidden left or right attack. The opponent prevents one.
        g = Game(("left","right"))
        for a,i in g.first.items():
            group = g.enemy_group(a if visible else "same",{"left":.5,"right":.5})
            for b,j in group.items():
                g.add(j,i,-1. if a==b else 1.)
        g.compile()
        plan,gap = g.equilibrium()
        score = g.score(plan)["worst"]
        assert abs(score-(-1. if visible else 0.))<1e-8
        if not visible:
            assert abs(plan.first["left"]-.5)<1e-8
        examples.append(dict(rootVisible=visible,score=score,first=plan.first))
    for _ in range(24):
        g=Game(("a","b"))
        # Later self observations may merge across both enemy actions and hidden boards.
        for w in (0,1):
            for a in g.menu:
                group=g.enemy_group((w if a=="a" else 0),{"l":.75,"r":.25})
                for response,row in group.items():
                    key=(a,"o",str(w if response=="r" else 0),("x","y"))
                    follow=g.follow_group(key,"x")
                    for choice,j in follow.items():
                        g.add(row,j,float(rng.uniform(-.5,.5)))
        g.compile()
        _,gap=g.equilibrium()
        plans=[]
        for a in g.menu:
            keys=[k for k in g.own if k[0]==a]
            for actions in itertools.product(*(list(g.own[k]) for k in keys)):
                plans.append(g.realization(Policy({a:1.},{k:{b:1.} for k,b in zip(keys,actions,strict=True)})))
        rows=np.asarray(plans)
        choices=list(itertools.product(*(tuple(s.values()) for s in g.enemy.values())))
        pay=(g.pay@rows.T).T
        normal=np.column_stack([rows@g.constant+pay[:,choice].sum(axis=1) for choice in choices])
        opt=matrix_value(normal)
        guess,_=g.equilibrium()
        err=abs(g.score(guess)["worst"]-opt)
        assert err<1e-7 and abs(gap)<1e-7
        worst=max(worst,err)
    return dict(normalFormComparisons=24,maximumValueError=worst,visibility=examples)
