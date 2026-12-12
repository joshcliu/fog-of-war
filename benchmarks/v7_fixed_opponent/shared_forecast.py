"""Given two target evaluations, grade pooled and separate reply forecasts."""
from collections import Counter, defaultdict
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_fixed_opponent import rollout_audit as audit

ROOT=audit.ROOT
ID='local-v7-shared-response-distribution-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID


def register():
    source=audit.OUT/'origins.json'
    audit.write(PLAN,dict(id=ID,source=str(source.relative_to(ROOT)),inputs=audit.digest(source),
        code=audit.digest(Path(__file__)),seed=3628090001,
        design='Use all 22 sibling action pairs from the prior audit that expose exactly identical observations and legal menus to a defender with identical parent state and bank. For each two-stream panel train on both first-stream replies, one to each focal action. In the four-stream panel train on the original action in stream zero and the alternative in stream one, with independent target streams. Predict both actions in the reserved remaining stream(s). Compare one private query per action with equal mixing of the same two queries for both actions. Score the full multiclass Brier loss; the comparison fixes the exact query budget. Group all actions and continuations at an origin. Resample opening clusters within each of the three panels and report each panel separately. Previous descriptive agreement inspected all streams. This is an offline mechanism diagnostic. No true defender identity, move or label may be supplied to a playing policy.',
        gate='Average the two actions and reserved streams within each eligible origin, then give origins equal weight. Require an observed mean Brier reduction of at least .03, a positive stratified opening-cluster 95% lower bound and at least 12 eligible origins. Report how many distinct origins had different training replies, plus correct final-action probabilities. If it passes, test whether the savings can buy enough samples of critical rival replies on decision-changing choices. Never pool when defender histories differ.'))


def brier(distribution, actual):
    return 1+sum(p*p for p in distribution.values())-2*distribution.get(actual,0.)


def score(r):
    streams=r['streams']
    picks=[streams[0][0]['reply'], streams[int(len(streams)==4)][1]['reply']]
    shared={m:n/2 for m,n in Counter(picks).items()}
    rows=[]
    for t in streams[len(streams)//2:]:
        for arm,entry in enumerate(t):
            label=entry['reply']
            assert label and all(picks)
            direct={picks[arm]:1.}
            rows.append((brier(direct,label),brier(shared,label),direct.get(label,0.),shared.get(label,0.)))
    return dict(index=r['index'],panel=r['panel'],opening=r['opening'],different=picks[0]!=picks[1],
                labels=len(rows),single=mean(x[0] for x in rows),pooled=mean(x[1] for x in rows),
                directMass=mean(x[2] for x in rows),pooledMass=mean(x[3] for x in rows))


def run():
    cfg=audit.read(PLAN)
    source=ROOT/cfg['source']
    assert audit.digest(source)==cfg['inputs'] and audit.digest(Path(__file__))==cfg['code']
    OUT.mkdir(exist_ok=False)
    rows=[score(r) for r in audit.read(source) if r['equivalent'] is True]
    audit.write(OUT/'held-out.json',rows)
    bins=defaultdict(lambda:defaultdict(list))
    for r in rows:
        bins[r['panel']][r['opening']].append(r)
    def stats(sub):
        return dict(origins=len(sub),labels=sum(r['labels'] for r in sub),
                    differentPredictions=sum(r['different'] for r in sub),
                    **{k:mean(r[k] for r in sub) for k in ('single','pooled','directMass','pooledMass')},
                    gain=mean(r['single']-r['pooled'] for r in sub))
    rng=random.Random(cfg['seed'])
    boot=[]
    for _ in range(8000):
        picked=[r['single']-r['pooled'] for fam in bins.values()
                for cluster in rng.choices(list(fam.values()),k=len(fam)) for r in cluster]
        boot.append(mean(picked))
    boot.sort()
    result=stats(rows)|dict(protocol=audit.digest(PLAN),interval=[boot[199],boot[7799]],
            byPanel={p:stats([r for r in rows if r['panel']==p]) for p in bins})
    result['passes']=len(rows)>=12 and result['gain']>=.03 and boot[199]>0
    audit.write(OUT/'result.json',result)
    print(result)


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
