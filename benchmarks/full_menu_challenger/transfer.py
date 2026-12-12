"""Apply the locked next-observation search to earlier, disjoint paired-action cases."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean
from math import isclose
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.checkpoint_routing.paired_reply import setup
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.contingent import transition
from benchmarks.contextual_search.reply_views import kernel
from benchmarks.full_menu_challenger.continuation import group_value
from benchmarks.submission_composition.study import read,save,sha


def choose(job):
    d,parent,index,old,request=job
    fish=setup(ROOT/parent,True)
    eligible=not old.get('abstain')
    row=dict(index=index,origin=request['origin'],actions=request['actions'],pick=0,cells=[],eligible=eligible)
    if not eligible:return row
    model,raw,buffer,*_=kernel()
    roots=old['samples']['uniform'];assert all(w==1 for f,w in roots)
    prior={f:1./len(roots) for f,w in roots}
    assert isclose(sum(prior.values()),1.)
    side=request['private']['side']=='white'
    for action in request['actions']:
        tree=transition(prior,action,model,raw,buffer)
        estimates=[]
        for rep in range(2):
            seed=d['seed']+10000*index+100*rep
            value=tree.terminal.get(1,0)-tree.terminal.get(2,0)
            groups=[]
            for j,(h,m,states) in enumerate(tree.allocate(8,Random(seed))):
                r=group_value(states,side,h,seed+2*j+1,fish)
                groups.append(dict(history=h,weight=m,solution=r))
                if r is None:
                    value=None;break
                value+=m*r['value']
            if tree.excluded_prior>.01:value=None
            estimates.append(dict(value=value,groups=groups))
        row['cells'].append(estimates)
    comparisons=[(a['value'],b['value']) for a,b in zip(*row['cells'],strict=True)]
    row['eligible']=all(a is not None and b is not None for a,b in comparisons)
    row['pick']=int(row['eligible'] and all(b>a for a,b in comparisons))
    return row


def main():
    design=Path(__file__).with_name('transfer-design.json')
    d=read(design);p=read(ROOT/d['origin']);native=read(ROOT/d['codeDesign'])
    out=ROOT/'results'/d['id'];out.mkdir(exist_ok=False);save(out/'design.json',d)
    past=ROOT/p['output'];prior_seal=read(past/'choices-sealed.json')
    source=read(ROOT/p['source'])
    forward=read(ROOT/native['parents'])
    used_seeds={r['originSeed'] for r in forward['cases'].values()};opens={r['opening'] for r in forward['cases'].values()}
    jobs=[]
    for i,f in enumerate(p['inputs']):
        old=past/f'case-{i:03d}/choice.json'
        assert sha(old)==prior_seal[str(i)] and sha(ROOT/f)==p['hashes'][f]
        req=read(ROOT/f)
        c=source['cases'][str(req['origin'])]
        prefix=read(ROOT/source['discovery']/c['id']/'prefix.json')
        assert ' '.join(e['move'] for e in prefix[:8]) not in opens and c.get('originSeed',c.get('seed')) not in used_seeds
        jobs.append((d,native['nativeParent'],i,read(old),req))
    with ProcessPoolExecutor(max_workers=6) as pool:
        for row in pool.map(choose,jobs):
            save(out/f"choice-{row['index']:03d}.json",row)
    paths=sorted(out.glob('choice-*.json'))
    assert len(paths)==37
    save(out/'choices-sealed.json',{f.name:sha(f) for f in paths})
    # Duplicate-check underlying, real finished action pairs without trusting their original selector scores.
    specs={(j['parent'],j['opponent'],j['repeat'],j['action']):j for j in source['jobs']}
    opponents=('release','misty-resolve');rows=[];usable=0
    for i,f in enumerate(paths):
        req=jobs[i][-1];choice=read(f);old=jobs[i][-2]
        assert choice['origin']==req['origin'] and choice['actions']==old['actions']
        usable+=choice['eligible'];scores={}
        for o in opponents:
            sc=Counter()
            for rep in range(4):
                rewards=[];receipts=[]
                for arm in range(2):
                    j=specs[req['origin'],o,rep,arm]
                    r=read(ROOT/source['output']/f"branch-{j['index']:04d}/result.json")
                    assert r['job']==j and r['status']=='complete'
                    receipts.append((j['seed'],r['receipt']))
                    side=req['private']['side']=='white'
                    rewards.append({'1-0':float(side),'0-1':float(not side),'1/2-1/2':.5}[r['result']])
                assert receipts[0]==receipts[1]
                for k,a in [('sharedObservation',choice['pick']),('original',0),('ordinary',old['picks']['U'])]:
                    sc[k]+=rewards[a]
            scores[o]=sc
        rows.append(dict(index=i,origin=req['origin'],scores=scores,pick=choice['pick'],ordinary=old['picks']['U']))
    totals={o:{k:sum(r['scores'][o][k] for r in rows) for k in ('original','ordinary','sharedObservation')} for o in opponents}
    ints={}
    for ctl in ('original','ordinary'):
        delta=[sum(r['scores'][o]['sharedObservation']-r['scores'][o][ctl] for o in opponents)/8. for r in rows]
        rng=Random(d['seed']+37);bs=sorted(mean(rng.choices(delta,k=len(rows))) for _ in range(20000))
        ints[ctl]=dict(gain=mean(delta),lo=bs[499],hi=bs[19499])
    passed=usable>=24 and all(v['sharedObservation']>max(v['ordinary'],v['original']) for v in totals.values()) and all(z['lo']>0 for z in ints.values())
    result=dict(usable=usable,origins=len(rows),archivedContinuations=16*len(rows),totals=totals,paired95=ints,passed=passed,
                switchedVersusOriginal=sum(r['pick'] for r in rows),source=sha(ROOT/p['source']),seal=sha(out/'choices-sealed.json'),rows=rows)
    save(out/'review.json',result);print({k:v for k,v in result.items() if k!='rows'},flush=True)

if __name__=='__main__':
    with compute_slot('disjoint transfer panel for locked next-observation native search'):
        main()
