"""Score frozen private rollout choices against independent original terminal replays."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def evaluate(path):
    p=read(path)
    out=ROOT/p['output']
    original=read(ROOT/p['historyStudy'])
    wire=read(ROOT/original['output']/'wire-review.json')
    assert wire['privateBranches']==len(original['jobs'])
    seal=read(out/'seal.json')
    assert all(sha(out/'cases'/(key+'.json'))==v for key,v in seal.items())
    outcomes=defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    for j in original['jobs']:
        r=read(ROOT/original['output']/f"branch-{j['index']:04d}"/'result.json')
        assert r['job']==j and r['status']=='complete'
        case=original['cases'][str(j['parent'])]
        m=case['actions'][j['action']]
        score=.5 if r['result']=='1/2-1/2' else float((r['result']=='1-0')==(case['side']=='white'))
        outcomes[case['id']][j['opponent']][m][j['repeat']]=score
    rows=[]
    for case in original['cases'].values():
        key=case['id'];s=read(out/'cases'/(key+'.json'))
        picks=dict(native=s['native'],prior=s['prior'],after=s['picks']['1'],eight=s['picks']['8'],rollout=s['picks']['96'])
        cells={}
        for defender,actions in outcomes[key].items():
            cells[defender]={k:sum(actions[m].values()) for k,m in picks.items()}
            assert all(set(actions[m])==set(range(original['repeats'])) for m in picks.values())
        rows.append(dict(id=key,group=case['originSeed'],picks=picks,realPoints=cells,
            paths=len(s['paths']),completed=sum(r['terminal'] for r in s['paths']),plies=sum(r['plies'] for r in s['paths']),
            seconds=s['seconds'],draws=len(s['samples']),modeled=s['scores']))
    scores={};diffs={}
    arms=('native','prior','after','eight','rollout')
    changed=sum(r['picks']['native']!=r['picks']['rollout'] for r in rows)
    for defender in original['opponents']:
        scores[defender]={a:sum(r['realPoints'][defender][a] for r in rows) for a in arms}
        diffs[defender]={}
        groups=sorted({r['group'] for r in rows})
        for a in ('native','after'):
            means=np.asarray([[sum((r['realPoints'][defender]['rollout']-r['realPoints'][defender][a])
                        for r in rows if r['group']==g),sum(2 for r in rows if r['group']==g)] for g in groups])
            rng=np.random.default_rng(p['seed'])
            draws=means[rng.integers(len(groups),size=(8000,len(groups)))].sum(1)
            diffs[defender][a]=np.quantile(draws[:,0]/draws[:,1],[.025,.975]).tolist()
    review=dict(observations=len(rows),separateFamilies=len({r['group'] for r in rows}),changed=changed,points=scores,
        twoRepeatsPerOrigin=True,paired95Difference=diffs,simulatedTrajectories=sum(r['paths'] for r in rows),
        terminalSimulations=sum(r['completed'] for r in rows),simulatedPlies=sum(r['plies'] for r in rows),
        caseLatencyMedian=float(np.median([r['seconds'] for r in rows])),caseLatency95=float(np.quantile([r['seconds'] for r in rows],.95)),
        differentProposals=sum(r['picks']['native']!=r['picks']['prior'] for r in rows),
        passes=changed>=4 and all(t['rollout']>max(t['native'],t['after']) for t in scores.values()),
        prospective=False,source=sha(Path(__file__)),seal=sha(out/'seal.json'))
    save(out/'outcomes.json',rows);save(out/'review.json',review);print(json.dumps(review))


if __name__=='__main__':
    with compute_slot('audit frozen rollout player selections against recorded terminal outcomes'):
        evaluate(Path(sys.argv[1]).resolve())
