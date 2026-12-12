"""Seal predictions from the moving seat, then grade against archived v7 moves."""
from collections import Counter, defaultdict
from math import log
from pathlib import Path
import gzip
import json
import random
import statistics
import sys
import time

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_shadow_reply.forecast import Queries, reconstruct, forecast


def frames(source):
    with gzip.open(ROOT / source, 'rt') as stream:
        return json.load(stream)['frames']


def private_inputs(records, seat, ply):
    start = int(seat == 'black')
    assert ply % 2 == start
    return ([f[seat] for f in records[:ply + 1]],
            [records[i+1]['move'] if i % 2 == start else None for i in range(ply)])


def marginal_priors(files):
    counts = defaultdict(Counter)
    for source in files:
        record = frames(source)
        for reply_ply in range(5, min(16, len(record))):
            counts[reply_ply][record[reply_ply]['move']] += 1
    return counts


def normalize(counts):
    total = sum(counts.values())
    return {m: n / total for m, n in counts.items()} if total else {}


def probability_parts(row, priors):
    forecast_vote = normalize(row['votes'])
    legal = normalize(row['uniform'])
    if not legal:
        return priors, priors
    restricted = normalize({m: priors[m] for m in legal if m in priors}) or legal
    base = {m: .5 * prob + .5 * restricted.get(m, 0.) for m, prob in legal.items()}
    shadow = {m: .5 * prob + .5 * forecast_vote.get(m, 0.) for m, prob in base.items()}
    assert abs(sum(base.values())-1.)<1e-8 and abs(sum(shadow.values())-1.)<1e-8
    return base, shadow


def score(rows, p):
    groups = defaultdict(list)
    for r in rows:
        if 'gain' in r:
            groups[r['family']].append(r['gain'])
    means = [statistics.mean(v) for v in groups.values()]
    rng = random.Random(p['bootstrapSeed'])
    bounds = sorted(statistics.mean(rng.choices(means, k=len(means))) for _ in range(5000)) if means else []
    gains = [r['gain'] for r in rows if 'gain' in r]
    lo, hi = (bounds[124], bounds[4874]) if bounds else (None, None)
    return dict(scheduled=len(rows), graded=len(gains), families=len(means),
                supported=sum(r.get('supported',False) for r in rows),
                rawSupportHits=sum(r.get('labelInMenus',False) for r in rows),
                baseTop1=sum(r.get('baseHit',False) for r in rows), shadowTop1=sum(r.get('shadowHit',False) for r in rows),
                baseMeanNLL=statistics.mean(r['baseLoss'] for r in rows if 'gain' in r) if gains else None,
                shadowMeanNLL=statistics.mean(r['shadowLoss'] for r in rows if 'gain' in r) if gains else None,
                gainPerOpening=statistics.mean(means) if means else None, opening95=[lo, hi],
                medianSeconds=statistics.median(r['elapsed'] for r in rows if 'elapsed' in r) if gains else None,
                qualifies=bool(len(gains)>=20 and len(means)>=10 and sum(r.get('supported',False) for r in rows)>=.75*len(gains)
                               and statistics.mean(means)>=.08 and lo>0))


def run(plan):
    assert all(digest(ROOT/k)==v for k,v in plan['pins'].items())
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    priors = marginal_priors(plan['priorGames'])
    env = scorer_env(ROOT,sys.executable) | {'FOW_PRIOR_MODEL': str(ROOT/plan['model']),
          'FOGITOS_ALIAS_ATTACK':'0', 'OPENBLAS_NUM_THREADS':'1', 'OMP_NUM_THREADS':'1'}
    shots = []
    for i,case in enumerate(plan['test']):
        data = frames(case['source'])
        ply, seat = case['ply'], case['seat']
        if ply + 2 >= len(data):
            shots.append({**case,'reason':'game ended'})
            continue
        observations, actions = private_inputs(data,seat,ply)
        action = data[ply+1]['move']   # The candidate move being priced, before its consequence is visible.
        started = time.monotonic()
        paths = reconstruct(seat,observations,actions,plan['particles'],plan['seed']+i)
        queries = Queries(ROOT/plan['brain'], ROOT/plan['engine'], env, plan['seed']+i)
        row = forecast(paths,seat=='white',action,plan['panel'],plan['seed']+1000+i,queries)
        base, shadow = probability_parts(row, normalize(priors[ply+2]))
        receipt = dict(index=i,move=action,paths=len(paths),forecast=row,base=base,shadow=shadow)
        write(out/f'prediction-{i}.json', receipt)
        # All forecast inputs and both distributions are now sealed.
        actual = data[ply+2]['move']
        def loss(dist):
            return -log(.98*dist.get(actual,0.)+.02/4208)
        def hit(dist):
            return bool(dist) and min(dist, key=lambda a:(-dist[a],a))==actual
        shots.append(dict(**case,action=action,actual=actual,elapsed=time.monotonic()-started,
                          supported=sum(row['votes'].values()) - row['metrics'].get('refusedMass',0.) > 1e-8,
                          labelInMenus=actual in row['uniform'],baseHit=hit(base),shadowHit=hit(shadow),
                          baseLoss=loss(base),shadowLoss=loss(shadow),gain=loss(base)-loss(shadow)))
        print(i,seat,'paths',len(paths),'queries',row['calls'],flush=True)
    write(out/'result.json',{'summary':score(shots,plan),'cases':shots})


if __name__=='__main__':
    p = json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(p['id']):
        run(p)
