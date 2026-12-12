"""Join sealed Linux choices to the paired, already played intervention games."""
from collections import Counter
from pathlib import Path
from statistics import mean
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha


def audit(p):
    output=ROOT/p['output']
    source=read(ROOT/p['source'])
    seals=read(output/'choices-sealed.json')
    assert len(seals)==len(p['inputs'])
    archived=ROOT/source['output']
    previous=read(archived/'rows.json')
    assert len(source['jobs'])==len(previous)
    table={(j['parent'],j['opponent'],j['repeat'],j['action']):j for j in source['jobs']}
    assert len(table)==len(source['jobs'])
    rows=[]
    for i,f in enumerate(p['inputs']):
        req=read(ROOT/f)
        path=output/f'case-{i:03d}/choice.json'
        assert sha(path)==seals[str(i)]
        choice=read(path)
        k=req['origin']
        assert choice['origin']==k and choice['actions']==req['actions']==source['cases'][str(k)]['actions']
        side=req['private']['side']
        points={}
        for opponent in ('release','misty-resolve'):
            points[opponent]=Counter()
            for repeat in range(4):
                controls=[]
                rewards=[]
                for a in (0,1):
                    j=table[k,opponent,repeat,a]
                    r=read(archived/f"branch-{j['index']:04d}/result.json")
                    assert r['job']==j and r['status']=='complete'
                    controls.append((j['seed'],r['receipt']))
                    rewards.append({'1-0':float(side=='white'),'0-1':float(side=='black'),'1/2-1/2':.5}[r['result']])
                assert controls[0]==controls[1]
                for key,action in zip(('uniform','ordered','first','second'),[*choice['picks'],0,1],strict=True):
                    points[opponent][key]+=rewards[action]
        rows.append(dict(index=i,origin=k,worlds=choice['worlds'],abstention=choice.get('abstain'),
                         picks=choice['picks'],points=points))
    scores={o:{arm:sum(r['points'][o][arm] for r in rows) for arm in ('uniform','ordered','first','second')}
            for o in ('release','misty-resolve')}
    effects=[sum(d['ordered']-d['uniform'] for d in r['points'].values())/8 for r in rows]
    rng=random.Random(p['seed']+39)
    boot=sorted(mean(rng.choices(effects,k=len(rows))) for _ in range(20000))
    interval=[boot[499],boot[19499]]
    return dict(positions=len(rows),archivedGames=16*len(rows),pointsPossiblePerOpponent=4*len(rows),
                switched=sum(r['picks'][0]!=r['picks'][1] for r in rows),abstentions=sum(bool(r['abstention']) for r in rows),
                scores=scores,meanEffect=mean(effects),interval=interval,
                passed=interval[0]>0 and all(v['ordered']>v['uniform'] for v in scores.values()),
                choicesSha256=sha(output/'choices-sealed.json'),sourcePlanSha256=sha(ROOT/p['source']),cases=rows)


if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('score independent paired observation-root decisions'):
        r=audit(p)
        path=ROOT/p['output']/'terminal-audit.json'
        if path.exists():assert read(path)==r
        else:save(path,r)
        print({k:v for k,v in r.items() if k!='cases'})
