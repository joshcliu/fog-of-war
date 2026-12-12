"""Compare the separated witnesses and original signatures at the failing decision."""
import itertools,json,sys
from pathlib import Path

def report(folder):
    files=sorted(folder.glob('prefix-*.json'))
    arms={p.stem:json.loads(p.read_text()) for p in files}
    rows={}
    for k,a in arms.items():
        t=a['rows'][-1]
        rows[k]=dict(arm=a['arm'],fixed=a['fixedCapacity'],sha=t['benchWitness'],
                     caps=t['observedCapacity'],trim=t['privateTrim'],pools=t['poolTrace'],
                     totalCacheHits=sum(t['transitionHits'] or 0 for t in a['rows']),
                     choice=t['benchChoice'])
    comparisons=[]
    for k,m in itertools.combinations(arms,2):
        v,w=arms[k]['rows'],arms[m]['rows']
        first=next((i+1 for i,(a,b) in enumerate(zip(v,w)) if a['fields']!=b['fields']),None)
        diffs=[] if first is None else [f for f in v[first-1]['fields'] if v[first-1]['fields'][f]!=w[first-1]['fields'][f]]
        targetdiffs=[f for f in v[-1]['fields'] if v[-1]['fields'][f]!=w[-1]['fields'][f]]
        comparisons.append(dict(a=k,b=m,first=first,firstFields=diffs,targetFields=targetdiffs))
    return dict(replicates=rows,comparisons=comparisons)
if __name__=='__main__':print(json.dumps(report(Path(sys.argv[1])),indent=2))
