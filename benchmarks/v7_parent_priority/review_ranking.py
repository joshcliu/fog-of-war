"""Recompute quartet selection yields and compare recorded results with raw files."""
import json
from pathlib import Path
import numpy as np
from register import ROOT, file_hash
from ranking import evaluate, summary, fit
from study import predict

def audit(path):
    out=ROOT/path; protocol=json.loads((out/'protocol.json').read_bytes())
    prior=ROOT/protocol['prior']; old=json.loads((prior/'protocol.json').read_bytes())
    model=json.loads((out/'locked.json').read_bytes())
    assert file_hash(out/'locked.json')==json.loads((out/'runtime.json').read_bytes())['model']
    rerun=fit(prior,protocol['seed'])
    assert np.allclose(model['weights'],rerun['weights'],rtol=1e-9,atol=1e-9)
    prior_openings={tuple(c['opening']) for group in old['cohorts'].values() for c in group}
    seen=set(); records=[]; ties=0; total=0
    tree=[(int(f),int(c),int(l),int(r),float(v)) for f,c,l,r,v in (s.split() for s in (prior/'model.txt').read_text().splitlines())]
    for group,rows in protocol['panels'].items():
        for i,c in enumerate(rows):
            opening=tuple(c['opening'])
            assert opening not in seen and opening not in prior_openings
            seen.add(opening)
            d=out/group/str(i)
            a=np.loadtxt(d/'output.txt',dtype=int,ndmin=2)
            raw=(a[:,:-1]@np.array(model['weights'])).reshape(-1,4)
            y=a[:,-1].reshape(-1,4)
            ties+=int(sum(np.ptp(raw,axis=1)<1e-12));total+=len(raw)
            # Independent stable computation of the exact expected outcome under a mixed draw.
            exp=np.exp(raw-raw.max(axis=1,keepdims=True))
            expected=(.25*y.mean(axis=1)+.75*(exp*y).sum(1)/exp.sum(1)).mean()
            entry=json.loads((d/'audit.json').read_bytes())
            assert entry['case']==c and entry['panel']==group
            assert abs(expected-entry['metrics']['pairwise'])<1e-10
            assert abs(entry['metrics']['uniform']-y.mean())<1e-12
            got=evaluate(a,np.array(model['weights']),tree)
            for key,v in got.items():
                stored=entry['metrics'][key]
                assert v==stored or (v is not None and stored is not None and abs(v-stored)<1e-10)
            records.append(entry['metrics'])
    result=json.loads((out/'result.json').read_bytes())
    recovered=summary(records,protocol['seed'])
    assert all(v==result['pooled'][key] for key,v in recovered.items())
    return dict(reproducedFit=True,disjointOpenings=len(seen),completeQuartets=total,tiedRankerScores=ties,
                trainingPairs=model['pairs'],trainingOrigins=model['informativeTrainingOrigins'],
                frozenModelSha=file_hash(out/'locked.json'),pooled=recovered,passed=result['passed'])

if __name__=='__main__':
    run='sketch5-v7-parent-ranking-2026-11-23-v1'
    result=audit(Path('results')/run)
    target=ROOT/'results/local-v7-parent-ranking-audit-2026-11-23-v1.json'
    body=json.dumps(result,indent=2)+'\n'
    if target.exists():assert body==target.read_text()
    else:target.write_text(body)
    print(body)
