"""Recalculate the streaming qualification using sealed private-origin output."""
import json
from pathlib import Path
from hashlib import sha256
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
JOB='sketch5-v7-streaming-group-scheduler-2026-11-23-v1'
MODES=('uniform','geometry','learned')

def audit():
    d=ROOT/'results'/JOB;p=json.loads((d/'protocol.json').read_bytes())
    assert p==json.loads((ROOT/'benchmarks/plans'/(JOB+'.json')).read_bytes())
    prior=ROOT/p['previousStudy'];assert (d/'model.hpp').read_bytes()==(prior/'model.hpp').read_bytes()
    first=json.loads((prior/'protocol.json').read_bytes())
    excluded={tuple(x['opening']) for k in ('training','diagnostic') for x in first[k]}
    sets=[tuple(c['opening']) for c in p['diagnostic']]
    assert len(sets)==len(set(sets))==16 and not set(sets)&excluded
    result=json.loads((d/'diagnostic.json').read_bytes()); parsed=[]
    for i,c in enumerate(p['diagnostic']):
        folder=d/'diagnostic'/str(i)
        logged=json.loads((folder/'audit.json').read_bytes());assert logged['case']==c
        rows={}
        for line in (folder/'output.txt').read_text().splitlines():
            v=line.split();m=MODES[int(v[4])];row=logged['arms'][m]
            for key,idx in [('fingerprint',0),('trueEdges',1),('correct',2),('false',3),('surveyed',5),('expanded',6),('boards',8),('threat',12),('nextAlive',13),('nextThreat',15)]:
                assert int(v[idx])==row[key]
            assert row['correct']<=row['trueEdges']
            rows[m]=row
        assert set(rows)==set(MODES) and len({v['trueEdges'] for v in rows.values()})==1
        parsed.append(rows)
    audit={}
    for m in MODES:
        r=result['metrics'][m]
        diffs=[((x[m]['correct']-x['uniform']['correct'])-.1*(x[m]['false']-x['uniform']['false']))/max(1,x[m]['trueEdges']) for x in parsed]
        assert abs(mean(diffs)-r['utilityGain'])<1e-10 and sum(x[m]['fingerprint']!=x['uniform']['fingerprint'] for x in parsed)==r['different']
        for k in ('correct','false','trueEdges','nextAlive','threat'):assert sum(x[m][k] for x in parsed)==r[k]
        audit[m]=dict(correct=r['correct'],falseWitnesses=r['false'],totalTrue=r['trueEdges'],different=r['different'],gain=r['utilityGain'],paired95=r['paired95'],ready=r['ready'],scoredPositions=sum(x[m]['trueEdges']>0 for x in parsed))
    return dict(verified=True,lockedWeights=sha256((d/'model.hpp').read_bytes()).hexdigest(),eligible=result['eligible'],metrics=audit)

if __name__=='__main__':
    o=audit();p=ROOT/'results/local-v7-streaming-group-scheduler-audit-2026-11-23.json'
    s=json.dumps(o,indent=2)+'\n'
    if p.exists():assert p.read_text()==s
    else:p.write_text(s)
    print(s)
