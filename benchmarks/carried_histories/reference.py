"""Independent Python rules audit of each carried trajectory and cloud."""
import math
from benchmarks.frontier_bridge.reference import choices


def check(row, case, model, odds, head, cache=None):
    depth=row['originDepth'];fen=row['originFen'];reps=row['originRepetitions']
    assert depth<=row['targetDepth']<=len(case['events'])
    logw=row['originLogWeight'];factors=[];used=0;zero=False
    for i in range(depth,row['targetDepth']):
        key=(fen,reps,i)
        if cache is not None and key in cache:options,z=cache[key]
        else:
            options,z=choices(fen,reps,case['events'][i],case['side'],model,odds,head)
            if cache is not None:cache[key]=options,z
        factors.append(z)
        if z==0:zero=True;break
        assert used<len(row['actions']) and row['actions'][used] in options
        fen,reps,_=options[row['actions'][used]];used+=1;logw+=math.log(z)
    assert len(row['factors'])==len(factors) and len(row['actions'])==used
    assert (row['fen'],row['repetitions'],row['depth'])==(fen,reps,depth+used)
    for x,y in zip(factors,row['factors']):assert math.isclose(x,y,rel_tol=1e-9,abs_tol=1e-13)
    if zero:assert row['globalLogWeight'] is None
    else:
        assert row['depth']==row['targetDepth']
        assert math.isclose(logw,row['globalLogWeight'],rel_tol=1e-10,abs_tol=1e-11)


def apply_record(table,row):
    p=table[row['id']]
    assert (p['fen'],p['repetitions'],p['depth'])==(row['originFen'],row['originRepetitions'],row['originDepth'])
    assert math.isclose(p['globalLogWeight'],row['originLogWeight'],rel_tol=1e-10,abs_tol=1e-11)
    if row['globalLogWeight'] is None:del table[row['id']]
    else:table[row['id']]={k:row[k] for k in ('id','fen','repetitions','depth','globalLogWeight')}


def compare(table, rows):
    actual={r['id']:r for r in rows};assert len(actual)==len(rows) and actual.keys()==table.keys()
    for i,p in table.items():
        q=actual[i];assert (p['fen'],p['repetitions'],p['depth'])==(q['fen'],q['repetitions'],q['depth'])
        assert math.isclose(p['globalLogWeight'],q['globalLogWeight'],rel_tol=1e-10,abs_tol=1e-11)
