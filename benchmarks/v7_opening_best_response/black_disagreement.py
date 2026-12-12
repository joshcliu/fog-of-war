"""Find the most frequently contested Black decision and test its terminal returns."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import statistics
import sys

from benchmarks.v7_opening_best_response import defended_policy as base


ID='local-v7-black-private-disagreement-2026-11-27-v1'
PLAN=base.PLANS/(ID+'.json')
OUT=base.ROOT/'results'/ID


def register():
    parent=json.loads(base.PLAN.read_bytes())
    pins=dict(parent['pins'])
    for f in (base.PLAN,Path(__file__).resolve()):
        pins[str(f.relative_to(base.ROOT))]=base.digest(f)
    base.write(PLAN,dict(id=ID,pins=pins,train=parent['train'],test=parent['test'],turns=8,
          bootstrapSeed=3461800001,
          question='In the single most frequently disputed Black decision after its opening move, does committing to one ordinary v7 alternative predict better full-game points across independent natural opening cohorts?',
          design='Use the same 100 training and 50 disjoint assessment timed Linux v7 self-play records. Select one complete Black private history, own turns two to eight, maximizing its number of training games minus the count of its modal native action. Require two actions with >=6 games and >=10% each; break ties by greater history count then hash. Inspect only private-history/action counts for enrollment. Among adequately sampled options select the highest Beta(1,1)-smoothed mean terminal points for Black (wins=1, draws=0.5); break ties lexically. Restrict substitutions to other adequately sampled actions at this key and certify legality from private observations. Seal player and policy before reading assessment outcomes.',
          gate='On the independent 50 games require at least 4 choosing the recommended action and 4 choosing another supported action at this key. Require positive observed point advantage for the recommended action in both cohorts. This is an observational lead only. The bootstrap describes conditional score variation, not a causal treatment effect. A passing table earns a fresh randomized full-game intervention with the same target in both arms. Otherwise retire this decision rule without moving to the runner-up key.'))


def collect(p,part,selected=None):
    by_key=defaultdict(list)
    outcomes={}
    for c in p[part]:
        with gzip.open(base.ROOT/c['source']) as f:
            g=json.load(f)
        outcomes[c['seed']]=({'1-0':0.,'1/2-1/2':.5,'0-1':1.}[g['result']],
                             [x['move'] for x in g['frames'][1:p['turns']*2+1]])
    for c in base.cases(p,part):
        if c.side!='black' or c.turn<2 or (selected and c.lookup!=selected):
            continue
        points,line=outcomes[c.seed]
        by_key[c.lookup].append(dict(seed=c.seed,turn=c.turn,action=c.native,points=points,
                                 prefix=line[:2*c.turn-1],legal=sorted(c.legal)))
    return by_key


def describe(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r['action']].append(r['points'])
    return {a:dict(games=len(v),points=sum(v),wdl=[v.count(s) for s in (1,.5,0)])
            for a,v in sorted(groups.items())}


def contrast(rows,best,options,seed):
    a=[r['points'] for r in rows if r['action']==best]
    b=[r['points'] for r in rows if r['action'] in options and r['action']!=best]
    if not a or not b:
        return dict(counts=[len(a),len(b)],difference=None)
    rng=random.Random(seed)
    boot=sorted(statistics.mean(rng.choices(a,k=len(a)))-statistics.mean(rng.choices(b,k=len(b))) for _ in range(5000))
    return dict(counts=[len(a),len(b)],difference=statistics.mean(a)-statistics.mean(b),descriptive95=[boot[124],boot[4874]])


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(base.digest(base.ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    training=collect(p,'train')
    candidates=[]
    for h,rows in training.items():
        counts=Counter(r['action'] for r in rows)
        options=sorted(a for a,n in counts.items() if n>=max(6,.1*len(rows)))
        if len(options)>=2:
            candidates.append((max(counts.values())-len(rows),-len(rows),h,options))
    if not candidates:
        base.write(OUT/'result.json',dict(qualifies=False,reason='no qualifying private history'))
        return
    _,_,h,options=min(candidates)
    rows=training[h]
    stats=describe(rows)
    best=min(options,key=lambda a:(-(stats[a]['points']+1)/(stats[a]['games']+2),a))
    assert len({tuple(r['legal']) for r in rows})==1 and set(options)<=set(rows[0]['legal'])
    table={'white':{},'black':{h:{a:best for a in options if a!=best}}}
    base.write(OUT/'policy.json',table)
    with (OUT/'player.py').open('x') as f:
        f.write(base.make_player(table,p['turns']))
    frozen=dict(key=h,turn=rows[0]['turn'],knownPrefixes=dict(Counter(' '.join(r['prefix']) for r in rows)),
             best=best,eligibleActions=options,trainActions=stats,policy=base.digest(OUT/'policy.json'),
             player=base.digest(OUT/'player.py'),training=contrast(rows,best,options,p['bootstrapSeed']))
    base.write(OUT/'frozen.json',frozen)
    held=collect(p,'test',h).get(h,[])
    for r in held:
        assert r['legal']==rows[0]['legal']
    result=contrast(held,best,options,p['bootstrapSeed']+1)
    qualifies=min(result['counts'])>=4 and result['difference']>0 and frozen['training']['difference']>0
    base.write(OUT/'result.json',dict(qualifies=qualifies,matched=len(held),evaluationGames=len(p['test']),
               testActions=describe(held),testContrast=result,seeds=[r['seed'] for r in held]))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with base.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
