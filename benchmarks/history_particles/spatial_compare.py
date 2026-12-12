"""Fresh family-held-out inference comparisons, conditional on surrogate gate."""
from collections import defaultdict
from pathlib import Path
import os,statistics,time
import torch
from benchmarks.history_particles.study import read,save
from benchmarks.history_particles.guidance_study import metrics
from benchmarks.history_particles.bridge_review import audit as exact_audit
from benchmarks.history_particles.surrogate_contracts import audit as model_audit
from research.history_particles import Query
from research.history_particles_native import NativeHistorySampler
from research.history_bridge import BridgeHistorySampler
from research.history_spatial_surrogate import make_model,SpatialHistorySampler

MODELS={}


def initialize(queue,root,checkpoints):
    global MODELS
    os.sched_setaffinity(0,{queue.get()});torch.set_num_threads(1);torch.set_num_interop_threads(1)
    for index,checkpoint in enumerate(checkpoints):
        payload=torch.load(Path(root)/checkpoint,map_location='cpu',weights_only=True)
        model=make_model(payload['kind']);model.load_state_dict(payload['state']);model.eval();MODELS[payload['kind']+str(index%2+1)]=model


def paired(job):
    root=Path(job['root']);out=root/job['output'];out.mkdir(exist_ok=False)
    query=Query.from_private(job['private']);save(out/'private.json',job['private']);rows={}
    for arm in job['order']:
        start=time.monotonic();args=(query,64,job['seed']);library=root/job['library']
        if arm=='baseline':sampler=NativeHistorySampler(*args,library=library)
        elif arm=='exact':sampler=BridgeHistorySampler(*args,library=library,mode='twisted')
        else:sampler=SpatialHistorySampler(*args,library=library,model=MODELS[arm])
        slices=[]
        while sampler.state=='running':
            left=3.-(time.monotonic()-start)
            if left<=0:break
            step=sampler.advance(min(left,.05));slices.append(step['elapsed'])
            if sampler.state!='complete':assert not sampler.histories()
        elapsed=time.monotonic()-start;value=sampler.export();save(out/(arm+'.json'),value)
        assert elapsed<=3.5 and max(slices,default=0)<=.55
        a=time.monotonic()
        checked=model_audit(job['private'],value,MODELS[arm]) if arm in MODELS else exact_audit(job['private'],value)
        rows[arm]=dict(state=sampler.state,seconds=elapsed,maxSlice=max(slices,default=0),
            completedPlies=sampler.depth,auditSeconds=time.monotonic()-a,**checked)
    result=dict(id=job['id'],family=job['family'],game=job['game'],side=job['private']['side'],ply=job['ply'],
        cpu=sorted(os.sched_getaffinity(0)),runs=rows)
    save(out/'summary.json',result);return result


def finalize(root,out,rows,jobs,bootstrap_seed):
    import random
    records={r['id']:r for r in rows};arms=['baseline','exact','additive1','additive2','spatial1','spatial2']
    for job in jobs:
        replay=read(root/job['path']);side=job['private']['side']
        full=dict(side=side,observations=[f[side] for f in replay['frames']],
            ownMoves={str(f['ply']):f['move'] for f in replay['frames'][1:] if (f['ply']%2==1)==(side=='white')})
        for arm in arms:
            value=read(root/job['output']/(arm+'.json'))
            records[job['id']]['runs'][arm].update(metrics(job['private'],value,replay,full))
    aggregates={}
    for arm in arms:
        rs=[r['runs'][arm] for r in rows]
        aggregates[arm]=dict(counts={s:sum(r['state']==s for r in rs) for s in ('complete','exhausted','running')},
            hiddenBrier=statistics.mean(r['hiddenBrier'] for r in rs),
            occupiedBrier=statistics.mean(r['occupiedBrier'] for r in rs if r['occupiedBrier'] is not None),
            emptyBrier=statistics.mean(r['emptyBrier'] for r in rs if r['emptyBrier'] is not None),
            lateComplete=sum(r['runs'][arm]['state']=='complete' for r in rows if r['ply']==48),
            actualEndpoints=sum(r['actualEndpointPresent'] for r in rs),meanSeconds=statistics.mean(r['seconds'] for r in rs))
    groups=defaultdict(list)
    for r in rows:groups[r['family']].append(r)
    assert len(groups)==12 and all(len(g)==6 for g in groups.values())
    rng=random.Random(bootstrap_seed);samples=[[rng.randrange(12) for _ in range(12)] for _ in range(10000)]
    base=aggregates['baseline'];gates={}
    for arm in ('spatial1','spatial2'):
        candidate=aggregates[arm]
        diffs=[statistics.mean(r['runs']['baseline']['hiddenBrier']-r['runs'][arm]['hiddenBrier'] for r in g) for _,g in sorted(groups.items())]
        boot=sorted(statistics.mean(diffs[i] for i in sample) for sample in samples);ci=[boot[250],boot[9750]]
        checks=dict(fourExtraComplete=candidate['counts']['complete']>=base['counts']['complete']+4,
            twoLateComplete=candidate['lateComplete']>=2,hiddenBrier5PercentBetter=candidate['hiddenBrier']<=.95*base['hiddenBrier'],
            occupiedNoRegression=candidate['occupiedBrier']<=base['occupiedBrier'],emptyNoRegression=candidate['emptyBrier']<=base['emptyBrier'],
            pairedFamilyIntervalPositive=ci[0]>0,
            noCompletionRegressionVsAdditive=candidate['counts']['complete']>=aggregates['additive'+arm[-1]]['counts']['complete'],
            noBrierRegressionVsAdditive=candidate['hiddenBrier']<=aggregates['additive'+arm[-1]]['hiddenBrier'])
        gates[arm]=dict(checks=checks,passed=all(checks.values()),pairedFamilyBrierImprovement95=ci)
    save(out/'sampling-results.json',rows)
    result=dict(aggregates=aggregates,models=gates,samplingGate=all(g['passed'] for g in gates.values()),playingGames=0,strengthQualified=False)
    save(out/'sampling-gate.json',result);return result
