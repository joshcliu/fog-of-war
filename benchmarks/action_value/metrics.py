"""Family-weighted outcome metrics with conservative censoring bounds."""
from collections import defaultdict
import math
import random
import statistics

def groups(rows,values):
    assert len(rows)==len(values);buckets=defaultdict(list)
    for row,value in zip(rows,values):
        assert math.isfinite(value);buckets[row['group']].append(float(value))
    return {k:statistics.mean(v) for k,v in sorted(buckets.items())}

def average(rows,values):return statistics.mean(groups(rows,values).values())

def weights(rows):
    buckets=defaultdict(list)
    for i,row in enumerate(rows):buckets[row['group']].append(i)
    result=[0.]*len(rows)
    for ix in buckets.values():
        for i in ix:result[i]=len(rows)/(len(buckets)*len(ix))
    assert abs(sum(result)-len(rows))<1e-8;return result

def mean_bounds(outcomes):
    assert len(outcomes)==4 and all(v is None or v in (0.,.5,1.) for v in outcomes)
    known=sum(v or 0. for v in outcomes);missing=sum(v is None for v in outcomes)
    return known/4,(known+missing)/4

def brier_bounds(row,prediction):
    assert len(prediction)==2 and all(math.isfinite(float(p)) and 0<=p<=1 for p in prediction)
    low=high=0.
    for outcomes,p in zip(row['outcomes'],prediction):
        assert len(outcomes)==4
        for y in outcomes:
            if y is None:high+=max(p*p,(1-p)**2)
            else:low+=(p-y)**2;high+=(p-y)**2
    return low/8,high/8

def choices(predictions):return [int(p[1]>p[0]) for p in predictions]

def policy_score(rows,selected):
    assert len(rows)==len(selected)
    bounds=[mean_bounds(r['outcomes'][a]) for r,a in zip(rows,selected)]
    return dict(lower=average(rows,[b[0] for b in bounds]),upper=average(rows,[b[1] for b in bounds]),
                alternativeFraction=average(rows,selected))

def gains(rows,selected,reference):
    assert len(rows)==len(selected)==len(reference);result=[]
    for row,a,b in zip(rows,selected,reference):
        assert a in (0,1) and b in (0,1)
        # The same action has exactly zero gain, including censored repeats.
        if a==b:result.append(0.);continue
        result.append(statistics.mean((0. if x is None else x)-(1. if y is None else y)
            for x,y in zip(row['outcomes'][a],row['outcomes'][b])))
    return result

def interval(rows,values,seed):
    grouped=list(groups(rows,values).values());rng=random.Random(seed)
    draws=sorted(statistics.mean(rng.choices(grouped,k=len(grouped))) for _ in range(10000))
    return dict(mean=statistics.mean(grouped),lower=draws[249],upper=draws[9749],groups=len(grouped))

def score(rows,predictions):
    assert len(rows)==len(predictions)
    bounds=[brier_bounds(r,p) for r,p in zip(rows,predictions)];selected=choices(predictions)
    returns=[mean_bounds(r['outcomes'][a]) for r,a in zip(rows,selected)]
    return dict(brierLower=average(rows,[x[0] for x in bounds]),brierUpper=average(rows,[x[1] for x in bounds]),
        scoreLower=average(rows,[x[0] for x in returns]),scoreUpper=average(rows,[x[1] for x in returns]),
        alternativeFraction=average(rows,selected),parents=len(rows),groups=len({r['group'] for r in rows}))

def compare(rows,predictions,baseline,seed):
    result=score(rows,predictions);base=score(rows,baseline)
    improvements=[brier_bounds(r,b)[0]-brier_bounds(r,p)[1] for r,p,b in zip(rows,predictions,baseline)]
    brier=interval(rows,improvements,seed);selected=choices(predictions)
    gain=interval(rows,gains(rows,selected,[0]*len(rows)),seed)
    baseline_gain=average(rows,gains(rows,selected,choices(baseline)))
    passed=(result['brierUpper']<=.97*base['brierLower'] and brier['lower']>0
            and gain['mean']>=.03 and gain['lower']>0 and baseline_gain>=0)
    return dict(passed=passed,model=result,baseline=base,brierImprovement=brier,
                gainOverOriginal=gain,conservativeGainOverCalibration=baseline_gain)

def contracts():
    rows=[dict(group='a',outcomes=[[0.]*4,[1.]*4]),dict(group='a',outcomes=[[0.]*4,[1.]*4]),
          dict(group='b',outcomes=[[1.]*4,[None]*4])]
    assert weights(rows)==[.75,.75,1.5] and average(rows,[0.,0.,1.])==.5
    assert gains(rows,[0,0,1],[0,0,1])==[0.,0.,0.]
    assert gains(rows,[1,1,1],[0,0,0])==[1.,1.,-1.]
    assert mean_bounds([1.,None,.5,0.])==(.375,.625)
    lo,hi=brier_bounds(rows[2],[.5,.5]);assert lo==.125 and hi==.25
    assert choices([[.1,.1],[.1,.9]])==[0,1]
    perfect=[dict(group=str(i),outcomes=[[0.]*4,[1.]*4]) for i in range(4)]
    check=compare(perfect,[[0.,1.]]*4,[[.5,.5]]*4,7);assert check['passed']
    return dict(passed=True,familyWeights=True,censorBounds=True,pairedSameActionCancellation=True,tieRetainsOriginal=True)
