"""Fixed-lag twisting versus proposal-only and frozen uniform control.

Consumed development histories only. No training, playing integration or games.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import multiprocessing, os, platform, statistics, sys, time, traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.contracts import semantic
from benchmarks.history_particles.bridge_contracts import run
from benchmarks.history_particles.bridge_review import audit
from benchmarks.history_particles.guidance_study import metrics
from research.history_particles import Query
from research.history_particles_native import NativeHistorySampler
from research.history_bridge import BridgeHistorySampler


def initialize(queue):
    os.sched_setaffinity(0,{queue.get()})


def paired(job):
    folder=ROOT/job['folder']; folder.mkdir(exist_ok=False)
    data=read(ROOT/job['private']); end=job['ply']
    private=dict(side=data['side'],observations=data['observations'][:end+1],
        ownMoves={p:m for p,m in data['ownMoves'].items() if int(p)<=end},liveEndpoint=True)
    save(folder/'query.json',private); rows={}; exports={}
    for budget in ('extended','wall'):
        order=job['order'] if budget=='extended' else list(reversed(job['order']))
        for arm in order:
            began=time.monotonic()
            query=Query.from_private(private)
            if arm=='baseline': sampler=NativeHistorySampler(query,job['particles'],job['seed'],library=ROOT/job['library'])
            else: sampler=BridgeHistorySampler(query,job['particles'],job['seed'],library=ROOT/job['library'],mode=arm,floor=job['floor'])
            slices=[]
            allowance=job['extendedSeconds'] if budget=='extended' else job['seconds']
            while sampler.state=='running':
                left=allowance-(time.monotonic()-began)
                if left<=0: break
                step=sampler.advance(min(left,job['sliceSeconds'])); slices.append(step['elapsed'])
                if sampler.state!='complete': assert not sampler.histories()
            elapsed=time.monotonic()-began; value=sampler.export(); key=budget+'-'+arm
            save(folder/(key+'.json'),value); exports[key]=value
            assert elapsed<=allowance+.5 and max(slices,default=0)<=job['sliceSeconds']+.5
            if budget=='wall':
                if sampler.state in ('complete','exhausted') and exports['extended-'+arm]['state']!='running':
                    assert semantic(value)==semantic(exports['extended-'+arm])
            started=time.monotonic(); checked=audit(private,value)
            rows[key]=dict(state=sampler.state,seconds=elapsed,auditSeconds=time.monotonic()-started,
                completedPlies=sampler.depth,maxSliceSeconds=max(slices,default=0),transitions=sampler.transitions,
                workUnits=sampler.work_units,nativeBatches=sampler.native_batches,
                bridgeBatches=sampler.bridge.batches if arm!='baseline' else 0,
                cacheHits=sampler.bridge.hits if arm!='baseline' else 0,**checked)
    result=dict(id=job['id'],case=job['case'],ply=end,gameId=job['gameId'],family=job['family'],
        cpu=sorted(os.sched_getaffinity(0)),runs=rows)
    save(folder/'summary.json',result); return result


def summarize(rows,arms):
    aggregates={}
    for budget in ('extended','wall'):
        for arm in arms:
            group=[r['runs'][budget+'-'+arm] for r in rows]
            aggregates[budget+'-'+arm]=dict(
                counts={s:sum(r['state']==s for r in group) for s in ('complete','exhausted','running')},
                meanSeconds=statistics.mean(r['seconds'] for r in group),
                actualEndpoints=sum(r['actualEndpointPresent'] for r in group),
                meanDistinctPaths=statistics.mean(r['distinctHistories'] for r in group),
                lateComplete=sum(r['runs'][budget+'-'+arm]['state']=='complete' for r in rows if r['ply']==48),
                **{metric:statistics.mean(r[metric] for r in group if r[metric] is not None)
                   for metric in ('hiddenBrier','occupiedBrier','emptyBrier','nextObservationSupport')})
    base=aggregates['wall-baseline']; primary=aggregates['wall-twisted']
    checks=dict(atLeastSixExtraComplete=primary['counts']['complete']>=base['counts']['complete']+6,
        atLeastOneLateComplete=primary['lateComplete']>=1,
        hiddenBrierGainAtLeast5Percent=primary['hiddenBrier']<=.95*base['hiddenBrier'],
        occupiedNoRegression=primary['occupiedBrier']<=base['occupiedBrier'],
        emptyNoRegression=primary['emptyBrier']<=base['emptyBrier'])
    return dict(aggregates=aggregates,checks=checks,developmentGate=all(checks.values()),
        primary='twisted',proposalOnlyIsDiagnostic=True,consumedDevelopment=True,
        heldOutQualified=False,strengthQualified=False,playingGames=0,modelTraining=False)


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True); args=parser.parse_args()
    plan=read(args.plan); out=ROOT/plan['output']; out.mkdir(exist_ok=False); began=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']}; assert pins==plan['hashes']; save(out/'inputs-before.json',pins)
            os.sched_setaffinity(0,{plan['cpus'][0]})
            save(out/'runtime.json',dict(python=sys.version,platform=platform.platform(),cpus=plan['cpus'],
                workers=plan['workers'],gpu=False,load=os.getloadavg(),startedAt=datetime.now(timezone.utc).isoformat()))
            save(out/'contracts.json',run(plan['contractSeed'],ROOT/plan['library']))
            (out/'paired').mkdir(exist_ok=False); rows=[]
            context=multiprocessing.get_context('spawn'); queue=context.Queue()
            for cpu in plan['cpus']: queue.put(cpu)
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=context,initializer=initialize,initargs=(queue,)) as pool:
                futures=[pool.submit(paired,job) for job in plan['jobs']]
                for future in as_completed(futures):
                    rows.append(future.result()); save(out/'progress.json',dict(completed=len(rows),total=len(futures)))
            rows.sort(key=lambda r:r['id']); byid={r['id']:r for r in rows}
            for job in plan['jobs']:
                folder=ROOT/job['folder']; private=read(folder/'query.json')
                replay=read(ROOT/plan['truthReplays'][job['case']]); full_private=read(ROOT/job['private']); truth={}
                for budget in ('extended','wall'):
                    for arm in plan['arms']:
                        key=budget+'-'+arm; truth[key]=metrics(private,read(folder/(key+'.json')),replay,full_private)
                        byid[job['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            save(out/'results.json',rows); save(out/'gate.json',summarize(rows,plan['arms']))
            after={p:sha(ROOT/p) for p in plan['hashes']}; save(out/'inputs-after.json',after); assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                finishedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-began))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-began)); raise


if __name__=='__main__': main()
