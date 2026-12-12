"""Score the 31 presealed decisions after complete, audited terminal branches."""
from collections import defaultdict
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def evaluate():
    design=ROOT/'benchmarks/exchange_choice/learned_choice_design.json'
    d=read(design);p=read(ROOT/d['branchProtocol'])
    f=ROOT/'results'/d['id']/'choices.json'
    sealed=read(f)
    assert sealed['designSha256']==sha(design) and sealed['branchSha256']==sha(ROOT/d['branchProtocol'])
    assert sealed['decisionGatePassed'] and len(sealed['cases'])==31
    archive=ROOT/p['output'];closed=read(archive/'review.json')
    assert closed['games']==256 and closed['cleanExits']==512 and read(archive/'protocol.json')==p
    jobs={(j['parent'],j['opponent'],j['repeat'],j['action']):j for j in p['jobs']}
    scores=defaultdict(lambda:dict(native=0.,alternative=0.,learned=0.));evidence=[]
    for r in sealed['cases']:
        idx=r['index']
        c=p['cases'][str(idx)]
        assert idx!=d['excludedOrigin'] and c['originSeed']==r['origin'] and c['actions']==r['actions']
        choose=int(r['timely'] and r['values'][1]-r['values'][0]>d['threshold'])
        assert choose==r['selected']
        point_row={}
        for op in p['opponents']:
            points=[0.,0.]
            for t in range(p['repeats']):
                pair=[]
                for a in (0,1):
                    j=jobs[idx,op,t,a]
                    z=read(archive/f"branch-{j['index']:04d}/result.json")
                    assert z['status']=='complete' and z['job']==j
                    pair.append((j['seed'],z['receipt']))
                    points[a]+=.5 if z['result']=='1/2-1/2' else float((z['result']=='1-0')==(c['side']=='white'))
                assert pair[0]==pair[1]
            point_row[op]=points
            for name,a in [('native',0),('alternative',1),('learned',choose)]:scores[op][name]+=points[a]
        evidence.append(dict(index=idx,origin=r['origin'],choose=choose,points=point_row))
    intervals={};means={}
    for name,a in [('native',0),('alternative',1)]:
        diffs=[sum(v[r['choose']]-v[a] for v in r['points'].values())/(len(p['opponents'])*p['repeats']) for r in evidence]
        rng=random.Random(d['seed']+27)
        boot=sorted(sum(rng.choices(diffs,k=31))/31 for _ in range(20000))
        intervals[name]=[boot[499],boot[19499]];means[name]=sum(diffs)/31
    ok=all(v[0]>0 for v in intervals.values()) and all(s['learned']>=s['native'] for s in scores.values())
    return dict(eligibleForPlayingScreen=ok,points=scores,outOf=31*p['repeats'],intervals=intervals,gains=means,
                cases=evidence,choicesHash=sha(f),auditedBranchReviewHash=sha(archive/'review.json'))


if __name__=='__main__':
    with compute_slot('grade sealed learned choices against both fixed choices'):
        review=evaluate()
        out=ROOT/'results/local-learned-exchange-choice-2026-11-18-v1/terminal-review.json'
        if out.exists():assert read(out)==review
        else:save(out,review)
        print({k:v for k,v in review.items() if k!='cases'})
