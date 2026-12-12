"""Seal whole source families before opening any continuation outcomes."""
from collections import Counter
from benchmarks.action_value.storage import read

def assign(rows):
    # Exact repeated 24-ply source prefixes share a family, regardless of the
    # private RNG/world sample. Conflicting intended splits move to training.
    buckets={}
    for row in rows:buckets.setdefault(tuple(row['prefix']),[]).append(row)
    result={}
    for members in buckets.values():
        splits={r['split'] for r in members};split=next(iter(splits)) if len(splits)==1 else 'train'
        group=min(r['index'] for r in members)
        for row in members:result[str(row['index'])]=dict(group=group,split=split,intendedSplit=row['split'])
    return result

def partition(plan,out,results):
    rows=[]
    for i,r in enumerate(results):
        if not r['eligible']:continue
        p=read(out/f'parent-{i:02d}/parent.json')
        moves=[f['move'] for f in p['frames'][1:]];assert len(moves)>=24
        rows.append(dict(index=i,split=plan['cases'][i]['split'],prefix=moves[:24]))
    mapping=assign(rows)
    counts={s:len({r['group'] for r in mapping.values() if r['split']==s}) for s in ('train','validation','test')}
    parents=Counter(r['split'] for r in mapping.values())
    return dict(passed=all(counts[s]>=v for s,v in plan['minimumGroups'].items()),mapping=mapping,
        groups=counts,parents=dict(parents),inputs=rows,outcomesOpened=False)

def contracts():
    r=assign([dict(index=0,split='train',prefix=['a']*24),dict(index=1,split='test',prefix=['a']*24),
              dict(index=2,split='validation',prefix=['b']*24)])
    assert r['0']['group']==r['1']['group']==0 and r['0']['split']==r['1']['split']=='train'
    assert r['2']['split']=='validation' and r['2']['group']==2
    return dict(passed=True,sharedPrefixGrouped=True,crossSplitCollisionToTrain=True)
