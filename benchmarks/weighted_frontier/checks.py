"""Python-rule oracle and partial-mass checks, independent of native scheduling."""
import math
from benchmarks.weighted_belief import reference as ref


def check(record,target,tol=1e-10):
    actual={(fen,reps):mass for fen,reps,mass in record['rows']}
    assert len(actual)==len(record['rows'])
    b=record['bounds'];c=math.fsum(actual.values());z=math.fsum(target.values())
    scale=max(c,z,b['upper'],1e-300);eps=tol*scale
    assert all(math.isfinite(x) for x in b.values())
    assert c>=0 and b['unresolved']>=0
    assert abs(c-b['current'])<=eps
    assert abs(c+b['unresolved']-b['upper'])<=eps
    assert c<=z+eps and z<=b['upper']+eps,('likelihood envelope',c,z,b)
    assert actual.keys()<=target.keys(),('partial support',actual.keys()-target.keys())
    assert all(v<=target[k]+eps for k,v in actual.items()),'double-counted path mass'
    tv=None
    if c>0:
        assert z>0
        tv=.5*math.fsum(abs(actual.get(k,0)/c-v/z) for k,v in target.items())
        assert tv<=b['distanceBound']+tol,('posterior distance',tv,b)
    expected=b['unresolved']/b['upper'] if b['upper'] else -1
    assert abs(expected-b['distanceBound'])<=tol
    if record['stats']['pending']==0:
        ref.compare(actual,target,tol)
        assert b['unresolved']==0
    return dict(tv=tv,likelihood=z,current=c,upper=b['upper'])


def monotone(previous,record,tol=1e-10):
    if previous is None:return
    a,b=previous['bounds'],record['bounds'];eps=tol*max(a['upper'],b['upper'],1e-300)
    assert b['current']+eps>=a['current']
    assert b['upper']<=a['upper']+eps
    if a['distanceBound']>=0 and b['distanceBound']>=0:
        assert b['distanceBound']<=a['distanceBound']+tol


def targets(case,model,odds,head):
    table=ref.initial(case['fen'],case.get('repetitions',''));tables=[table]
    for event in case['events']:
        table=ref.step(table,event,case['side'],model,odds,head);tables.append(table)
    return tables
