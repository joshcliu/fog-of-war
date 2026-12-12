"""Fit a single private strategy per seat using terminal returns from the complete cross."""
from itertools import product
import random
from statistics import mean

WHITE = ("reserve","white-center","white-queenside","white-flank")
BLACK = ("reserve","black-center","black-caro","black-flank")


def grid():
    for a,b,c in product(range(9),repeat=3):
        d = 8-a-b-c
        if d>=0:
            yield tuple(v/8 for v in (a,b,c,d))


def panel(rows, start, n):
    by_seed={}
    for row in rows:
        assert row["color"]=="white"
        key=row["arm"],row["opponent"]
        cell=by_seed.setdefault(row["seed"],{})
        assert key not in cell and row["points"] in (0,.5,1)
        cell[key]=row["points"]
    assert set(by_seed)==set(range(start,start+n))
    assert all(set(m)==set(product(WHITE,BLACK)) for m in by_seed.values())
    return by_seed


def view(cell, side):
    if side=="white":
        return [[cell[w,b] for w in WHITE] for b in BLACK]
    return [[1-cell[w,b] for b in BLACK] for w in WHITE]


def values(table, mix):
    return [sum(p*v for p,v in zip(mix,row)) for row in table]


def fit(by_seed, side):
    average = {k:mean(cell[k] for cell in by_seed.values()) for k in product(WHITE,BLACK)}
    table = view(average,side)
    def order(mix):
        scores=values(table,mix)
        return (round(min(scores),10),round(mean(scores),10),mix[0],tuple(mix))
    best=max(grid(),key=order)
    return dict(mix=best,against=values(table,best),native=values(table,(1,0,0,0)))


def grade(by_seed,rows,side,mix):
    options=WHITE if side=="white" else BLACK
    support={a for a,w in zip(options,mix) if w}
    own_fail=sum(r["failedSide"]==side and (r["arm"] if side=="white" else r["opponent"]) in support for r in rows)
    scores=[];native=[];gains=[]
    for _,cell in sorted(by_seed.items()):
        tab=view(cell,side)
        a=values(tab,mix); c=values(tab,(1,0,0,0))
        scores.append(a);native.append(c);gains.append(mean(a)-mean(c))
    candidate=list(map(mean,zip(*scores)));control=list(map(mean,zip(*native)))
    low_gain=min(candidate)-min(control)
    avg=mean(gains)
    rng=random.Random(19030611)
    boot=sorted(mean(rng.choices(gains,k=len(gains))) for _ in range(5000))
    return dict(against=candidate,native=control,meanGain=avg,worstCaseGain=low_gain,
        interval=[boot[124],boot[4874]],activePolicyOwnForfeits=own_fail,
        passed=mix[0]<1 and low_gain>=.04 and avg>=.04 and boot[124]>0 and own_fail==0)
