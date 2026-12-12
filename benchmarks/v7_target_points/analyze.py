"""Score a frozen move proposal by terminal points on existing paired v7 forks."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_target_response.policy import features

WHITE = {'1-0':1.,'1/2-1/2':.5,'0-1':0.}


def score(result, side):
    return WHITE[result] if side==0 else 1.-WHITE[result]


def outcomes(row):
    return [(score(rep['outcomes']['native']['result'],row['side']),
             score(rep['outcomes']['alternative']['result'],row['side'])) for rep in row['replicates']]


def fit(rows, penalty):
    assert rows and all(r['split']=='development' and r['enrolled'] for r in rows)
    x = np.stack([features(r) for r in rows])
    y = np.array([np.mean([a-n for n,a in outcomes(r)]) for r in rows])
    return np.linalg.solve(x.T@x+penalty*np.eye(x.shape[1]),x.T@y)


def summarize(held, coef, bootstrap_seed, cutoff):
    sums={name:Counter() for name in ('native','specialist')}
    blocks=defaultdict(dict)
    switches=0
    conversions=Counter()
    for row in held:
        assert row['split']=='held-out' and row['side'] not in blocks[row['block']]
        ds=[]
        if row['enrolled']:
            switch = float(features(row)@coef)>cutoff
            switches += int(switch)
            for n,a in outcomes(row):
                selected=a if switch else n
                sums['native'][n]+=1
                sums['specialist'][selected]+=1
                if switch:conversions[f'{n:g} to {selected:g}']+=1
                ds.append(selected-n)
        blocks[row['block']][row['side']]=float(np.mean(ds)) if ds else 0.
    assert all(set(pair)=={0,1} for pair in blocks.values())
    diffs=[(pair[0]+pair[1])/2 for pair in blocks.values()]
    rng=random.Random(bootstrap_seed)
    draws=sorted(sum(rng.choices(diffs,k=len(diffs)))/len(diffs) for _ in range(10000))
    def record(c):
        total=sum(c.values())
        return dict(wins=c[1.],draws=c[.5],losses=c[0.],games=total,points=c[1.]+c[.5]*.5)
    return dict(records={k:record(c) for k,c in sums.items()},switches=switches,
                switchTransitions=dict(conversions),pairedGain=float(np.mean(diffs)),
                openingPaired95=[draws[249],draws[9749]],
                byColor={color:float(np.mean([p[i] for p in blocks.values()])) for i,color in enumerate(('white','black'))})


def run(path):
    plan=json.loads(path.read_bytes())
    source=ROOT/plan['source']
    result=json.loads((source/'result.json').read_bytes())
    assert hashlib.sha256((source/'protocol.json').read_bytes()).hexdigest()==plan['sourceProtocolSha256']
    for k,h in plan['hashes'].items():
        assert hashlib.sha256((ROOT/k).read_bytes()).hexdigest()==h,k
    rows=[json.loads(l) for l in (source/'forks-closed.jsonl').read_bytes().splitlines()]
    assert len(rows)==result['scheduled']==128 and all(r['ok'] for r in rows) and not (source/'failure.json').exists()
    rows=[r['row'] for r in rows]
    assignments=json.loads((source/'protocol.json').read_bytes())['origins']
    assert sorted(r['index'] for r in rows)==list(range(128))
    for r in rows:
        spec=assignments[r['index']]
        assert all(r[k]==spec[k] for k in ('block','side','split','turn'))
        if r['enrolled']:
            assert [b['seed'] for b in r['replicates']]==spec['futureSeeds']
            for b in r['replicates']:
                for o in b['outcomes'].values(): assert o['result'] in WHITE
    dev=[r for r in rows if r['split']=='development' and r['enrolled']]
    held=[r for r in rows if r['split']=='held-out']
    den=sum(r['enrolled'] for r in held)
    report=dict(development=len(dev),heldOutEnrolled=den,forfeits=result['forfeits'],primary='terminal game points')
    if len(dev)>=64 and den>=24 and not result['forfeits']:
        coef=fit(dev,plan['penalty'])
        metrics=summarize(held,coef,plan['bootstrapSeed'],0.)
        report.update(coefficients=coef.tolist(),heldOut=metrics,qualifiesForFreshGames=bool(
            metrics['switches']>=8 and metrics['pairedGain']>=.05 and metrics['openingPaired95'][0]>0))
    else:
        report.update(qualifiesForFreshGames=False,reason='insufficient coverage or recorded forfeits')
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    (out/'result.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    return report


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2))
