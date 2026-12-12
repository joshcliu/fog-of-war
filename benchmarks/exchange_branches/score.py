"""Score sealed arms on matched archived games and bootstrap whole opening families."""
from collections import Counter
from pathlib import Path
from statistics import mean
import random
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def audit(p):
    out=ROOT/p['output']
    seals=read(out/'choices-sealed.json')
    source=read(ROOT/p['source'])
    history=ROOT/source['output']
    jobs={(j['parent'],j['opponent'],j['repeat'],j['action']):j for j in source['jobs']}
    assert len(jobs)==len(source['jobs'])
    opponents=('release','misty-resolve')
    arms=('U','S','E','SE','original')
    assert len(seals)==len(p['inputs'])==37
    rows=[]
    for i,path in enumerate(p['inputs']):
        req=read(ROOT/path)
        f=out/f'case-{i:03d}/choice.json'
        assert sha(f)==seals[str(i)]
        ch=read(f)
        k=req['origin']
        assert ch['origin']==k and ch['actions']==req['actions']==source['cases'][str(k)]['actions']
        side=req['private']['side']
        picks=dict(ch['picks'],original=0)
        pts={}
        for opp in opponents:
            nums=Counter()
            for t in range(4):
                rewards=[]
                conditions=[]
                for a in (0,1):
                    j=jobs[k,opp,t,a]
                    result=read(history/f"branch-{j['index']:04d}/result.json")
                    assert result['status']=='complete' and result['job']==j
                    conditions.append((j['seed'],result['receipt']))
                    rewards.append({'1-0':float(side=='white'),'0-1':float(side=='black'),
                                    '1/2-1/2':.5}[result['result']])
                assert conditions[0]==conditions[1]
                for arm in arms:
                    nums[arm]+=rewards[picks[arm]]
            pts[opp]=nums
        cells=ch['cells']
        cell=cells.get('SE',{})
        rows.append(dict(index=i,origin=k,picks=picks,points=pts,abstention=ch.get('abstain'),actions=req['actions'],
                         worlds=ch['worlds'],witnesses=cell.get('witnesses',0),expanded=cell.get('expandedAfterCapture',0),
                         firstIsCapture=ch.get('firstIsCapture'),work={a:{key:c[key] for key in ('expandedAfterCapture','redirects','expansions','passes','seconds','witnesses')} for a,c in cells.items()}))
    scores={o:{a:sum(r['points'][o][a] for r in rows) for a in arms} for o in opponents}
    intervals={}
    for control in ('U','original'):
        delta=[sum(r['points'][o]['SE']-r['points'][o][control] for o in opponents)/8 for r in rows]
        rng=random.Random(p['seed']+29)
        boot=sorted(sum(rng.choices(delta,k=len(rows)))/len(rows) for _ in range(20000))
        intervals[control]=dict(effect=mean(delta),lower=boot[499],upper=boot[19499])
    active=sum(r['expanded']>0 for r in rows)
    usable=sum(not r['abstention'] for r in rows)
    passed=(active>=4 and usable>=24 and all(i['lower']>0 for i in intervals.values()) and
            all(sc['SE']>max(sc['U'],sc['original']) for sc in scores.values()))
    return dict(scores=scores,pairedIntervals=intervals,openings=len(rows),usable=usable,withCompletedExpansion=active,
                archivedContinuations=16*len(rows),pointsPossiblePerOpponent=4*len(rows),
                changedVersusUniform=sum(r['picks']['SE']!=r['picks']['U'] for r in rows),passed=passed,
                sourcePlanSha256=sha(ROOT/p['source']),sealedChoicesSha256=sha(out/'choices-sealed.json'),cases=rows)

if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('score exchange-branch search against archived matched continuations'):
        r=audit(p)
        dest=ROOT/p['output']/'terminal-audit.json'
        if dest.exists(): assert read(dest)==r
        else: save(dest,r)
        print({k:v for k,v in r.items() if k!='cases'})
