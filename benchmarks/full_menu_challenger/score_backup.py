"""Audit sealed conditional native forecasts using both prospectively played first moves."""
from collections import Counter
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean
import sys,json
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import observation
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read,save,sha


def score():
    d=read(Path(__file__).with_name('continuation-design.json'))
    p=read(ROOT/d['parents']);out=ROOT/'results'/d['id'];live=ROOT/p['output']
    primary=read(live/'challenger-review.json')
    forecasts=read(out/'sealed.json')
    assert all(sha(ROOT/k)==v for k,v in forecasts['hashes'].items())
    assert sha(out/'mode-forecasts.json')==read(out/'mode-seal.json')['forecasts']
    modes=read(out/'mode-forecasts.json')
    rows={c['index']:dict(index=c['index'],points=defaultdict(Counter)) for c in p['cases'].values()}
    paths=[]
    results={}
    for j in p['jobs']:
        c=p['cases'][str(j['parent'])]
        key=f"choice-{c['index']:02d}.json"
        assert sha(out/key)==forecasts['choices'][key]
        f=read(out/key)
        assert f['actions']==c['actions']
        rows[c['index']]['pick']=f['pick']
        folder=live/f"branch-{j['index']:04d}"
        r=read(folder/'result.json')
        assert r['job']==j and r['status']=='complete'
        score={'1-0':float(c['side']=='white'),'0-1':float(c['side']=='black'),'1/2-1/2':.5}[r['result']]
        results[c['index'],j['opponent'],j['repeat'],j['action']]=score
        if r['plies']<=2:continue
        b,_,_,_=position(p,c);side=b.turn
        with (folder/'moves.jsonl').open() as stream:
            native=json.loads(next(stream))['move']; reply=json.loads(next(stream))['move']
        assert native==c['actions'][j['action']]
        b.push_uci(native);first=observation(b,side)
        b.push_uci(reply);hist=first+'|'+observation(b,side)
        def top_share(dist,key,n):
            if key not in dist:return 0.
            higher=sum(v>dist[key] for v in dist.values())
            tied=sum(v==dist[key] for v in dist.values())
            return min(1.,max(0.,(n-higher)/tied))
        broad=f['cells'][j['action']]['histories'];mode=modes[str(c['index'])][j['action']]
        paths.append(dict(origin=c['index'],job=j['index'],action=native,reply=reply,privateHistory=hist,
                          learnedMass=broad.get(hist,0.),top8=top_share(broad,hist,8),modeMass=mode['histories'].get(hist,0.),
                          modeledReply=reply in mode['actions']))
    for c in rows.values():
        for o in p['opponents']:
            for rep in range(2):
                for a,k in [(0,'native'),(1,'challenger'),(c['pick'],'observationSearch')]:
                    c['points'][o][k]+=results[c['index'],o,rep,a]
    totals={o:{k:sum(r['points'][o][k] for r in rows.values()) for k in ('native','challenger','observationSearch')} for o in p['opponents']}
    intervals={}
    for control in ('native','challenger'):
        effects=[sum(t['observationSearch']-t[control] for t in r['points'].values())/4 for r in rows.values()]
        rng=Random(d['seed']+71)
        draws=sorted(sum(rng.choices(effects,k=len(effects)))/len(effects) for _ in range(20000))
        intervals[control]=dict(change=mean(effects),lower=draws[499],upper=draws[19499])
    gate=all(t['observationSearch']>max(t['native'],t['challenger']) for t in totals.values()) and all(x['lower']>0 for x in intervals.values())
    return dict(scores=totals,paired95=intervals,passed=gate,openings=len(rows),branches=primary['verified']['games'],
                comparableNextDecisions=len(paths),fullReplyViewCovered=sum(s['learnedMass']>0 for s in paths),
                partialModeViewCovered=sum(s['modeMass']>0 for s in paths),topEightCredits=sum(s['top8'] for s in paths),
                actualReplyInEitherMode=sum(s['modeledReply'] for s in paths),cases=list(rows.values()),matchedHistories=paths)


if __name__=='__main__':
    with compute_slot('score sealed next-view native searches independently of the primary action comparison'):
        r=score();d=read(Path(__file__).with_name('continuation-design.json'))
        dest=ROOT/'results'/d['id']/'outcomes.json'
        if dest.exists():assert read(dest)==json.loads(json.dumps(r))
        else:save(dest,r)
        print({k:v for k,v in r.items() if k not in ('matchedHistories','cases')})
