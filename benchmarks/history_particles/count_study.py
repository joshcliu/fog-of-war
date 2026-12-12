"""Exact counting acceleration; consumed development, not playing strength."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from datetime import datetime,timezone
import json,multiprocessing,os,platform,statistics,subprocess,sys,time,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.count_contracts import run,semantic
from benchmarks.history_particles.native_contracts import run as native_contracts
from benchmarks.history_particles.bridge_review import audit
from benchmarks.history_particles.guidance_study import metrics
from research.history_particles import Query
from research.history_bridge import BridgeHistorySampler
from research.history_bridge_count import CountHistorySampler


def initialize(queue):os.sched_setaffinity(0,{queue.get()})


def paired(job):
    folder=ROOT/job['folder'];folder.mkdir(exist_ok=False)
    data=read(ROOT/job['private']);end=job['ply']
    private=dict(side=data['side'],observations=data['observations'][:end+1],
        ownMoves={p:m for p,m in data['ownMoves'].items() if int(p)<=end},liveEndpoint=True)
    save(folder/'query.json',private);exports={};rows={}
    for budget in ('fixed','wall'):
        for arm in (job['order'] if budget=='fixed' else list(reversed(job['order']))):
            if budget=='fixed' and arm=='uniform':continue
            began=time.monotonic();cls=CountHistorySampler if arm=='count' else BridgeHistorySampler
            sampler=cls(Query.from_private(private),job['particles'],job['seed'],library=ROOT/job['library'],
                mode='off' if arm=='uniform' else 'twisted')
            slices=[]
            if budget=='fixed':
                step=sampler.advance(120.,job['fixedWork']);slices.append(step['elapsed'])
                if sampler.state=='running' and step['work']!=job['fixedWork']:raise TimeoutError('Fixed work deadline')
            else:
                while sampler.state=='running':
                    left=job['seconds']-(time.monotonic()-began)
                    if left<=0:break
                    step=sampler.advance(min(left,job['sliceSeconds']));slices.append(step['elapsed'])
                    if sampler.state!='complete':assert not sampler.histories()
            elapsed=time.monotonic()-began;value=sampler.export();key=budget+'-'+arm
            save(folder/(key+'.json'),value);exports[key]=value
            if budget=='wall':
                assert elapsed<=job['seconds']+.5 and max(slices,default=0)<=job['sliceSeconds']+.5
                if arm!='uniform' and value['state']!='running' and exports['fixed-'+arm]['state']!='running':
                    assert semantic(value)==semantic(exports['fixed-'+arm])
            began=time.monotonic();checked=audit(private,value,check_probabilities=False)
            rows[key]=dict(state=sampler.state,seconds=elapsed,auditSeconds=time.monotonic()-began,
                completedPlies=sampler.depth,workUnits=sampler.work_units,transitions=sampler.transitions,
                maxSliceSeconds=max(slices,default=0),**checked)
    assert semantic(exports['fixed-old'])==semantic(exports['fixed-count']),job['id']
    result=dict(id=job['id'],case=job['case'],ply=end,cpu=sorted(os.sched_getaffinity(0)),runs=rows)
    save(folder/'summary.json',result);return result


def summarize(rows):
    ratios=[r['runs']['fixed-old']['seconds']/r['runs']['fixed-count']['seconds'] for r in rows]
    aggregates={}
    for arm in ('uniform','old','count'):
        group=[r['runs']['wall-'+arm] for r in rows]
        aggregates[arm]=dict(counts={s:sum(r['state']==s for r in group) for s in ('complete','exhausted','running')},
            meanSeconds=statistics.mean(r['seconds'] for r in group),
            meanCompletedPlies=statistics.mean(r['completedPlies'] for r in group),
            actualEndpoints=sum(r['actualEndpointPresent'] for r in group),
            meanDistinctPaths=statistics.mean(r['distinctHistories'] for r in group),
            lateComplete=sum(r['ply']==48 and r['runs']['wall-'+arm]['state']=='complete' for r in rows),
            **{m:statistics.mean(r[m] for r in group if r[m] is not None) for m in
               ('hiddenBrier','occupiedBrier','emptyBrier','nextObservationSupport')})
    b=aggregates['uniform'];c=aggregates['count'];o=aggregates['old'];speed=statistics.median(ratios)
    acceleration=dict(twofoldFixedWorkSpeedup=speed>=2,
        atLeastSixExtraCompleteOverExpanded=c['counts']['complete']>=o['counts']['complete']+6)
    inference=dict(atLeastSixExtraCompleteOverUniform=c['counts']['complete']>=b['counts']['complete']+6,
        atLeastOneLateComplete=c['lateComplete']>=1,
        brierImprovementFivePercent=c['hiddenBrier']<=.95*b['hiddenBrier'],
        occupiedNoRegression=c['occupiedBrier']<=b['occupiedBrier'],emptyNoRegression=c['emptyBrier']<=b['emptyBrier'])
    return dict(aggregates=aggregates,medianFixedWorkSpeedup=speed,accelerationChecks=acceleration,
        accelerationGate=all(acceleration.values()),inferenceChecks=inference,inferenceGate=all(inference.values()),
        consumedDevelopment=True,heldOutQualified=False,strengthQualified=False,playingGames=0)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);began=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes'];save(out/'inputs-before.json',pins)
            os.sched_setaffinity(0,{plan['cpus'][0]})
            save(out/'runtime.json',dict(python=sys.version,platform=platform.platform(),cpus=plan['cpus'],
                workers=plan['workers'],gpu=False,load=os.getloadavg(),startedAt=datetime.now(timezone.utc).isoformat()))
            library=out/'history_count.so'
            command=['g++','-std=c++17','-O3','-shared','-fPIC','benchmarks/history_particles/count_kernel.cpp','-o',str(library)]
            compiled=subprocess.run(command,capture_output=True,text=True,timeout=120,check=True)
            save(out/'build.json',dict(command=command,compiler=subprocess.check_output(['g++','--version'],text=True),
                stdout=compiled.stdout,stderr=compiled.stderr,librarySha256=sha(library)))
            save(out/'native-contracts.json',native_contracts(plan['contractSeed'],library))
            save(out/'contracts.json',run(plan['contractSeed']+1000,library))
            (out/'paired').mkdir();rows=[];context=multiprocessing.get_context('spawn');queue=context.Queue()
            for cpu in plan['cpus']:queue.put(cpu)
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=context,initializer=initialize,initargs=(queue,)) as pool:
                futures=[pool.submit(paired,j) for j in plan['jobs']]
                for f in as_completed(futures):
                    rows.append(f.result());temp=out/'progress.tmp'
                    temp.write_text(json.dumps(dict(completed=len(rows),total=len(futures))));temp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id']);byid={r['id']:r for r in rows}
            for job in plan['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json');truth={}
                replay=read(ROOT/plan['truthReplays'][job['case']]);full=read(ROOT/job['private'])
                for key in byid[job['id']]['runs']:
                    truth[key]=metrics(private,read(folder/(key+'.json')),replay,full)
                    byid[job['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            save(out/'results.json',rows);save(out/'gate.json',summarize(rows))
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                seconds=time.monotonic()-began,finishedAt=datetime.now(timezone.utc).isoformat()))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-began));raise


if __name__=='__main__':main()
