"""Paired fixed-work parity and equal-time cost study of a bounded rules cache."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import json
import multiprocessing
import os
from pathlib import Path
import platform
import statistics
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.cache_contracts import run, semantic
from benchmarks.history_particles.review import audit, truth_audit
from benchmarks.history_particles.study import read, save, sha
from benchmarks.history_particles.study_v2 import initialize
from research.history_particles import Query, HistorySampler
from research.history_particles_cached import CachedHistorySampler


def execute(private, job, arm, mode, folder):
    started = time.monotonic()
    query = Query.from_private(private)
    cls = CachedHistorySampler if arm == 'cache' else HistorySampler
    kwargs = dict(position_capacity=job['positionCapacity'], transition_capacity=job['transitionCapacity']) if arm == 'cache' else {}
    sampler = cls(query, job['particles'], job[mode+'Seed'], **kwargs)
    durations = []
    if mode == 'fixed':
        step = sampler.advance(60., max_work=job['fixedWork'])
        durations.append(step['elapsed'])
        if sampler.state == 'running' and step['work'] != job['fixedWork']:
            raise TimeoutError('Fixed-work comparison exceeded its protective wall limit')
    else:
        while sampler.state == 'running':
            left = job['seconds'] - (time.monotonic()-started)
            if left <= 0:
                break
            step = sampler.advance(min(job['sliceSeconds'], left))
            durations.append(step['elapsed'])
            if sampler.state != 'complete':
                assert not sampler.histories()
    seconds = time.monotonic()-started
    exported = sampler.export()
    save(folder/(mode+'-'+arm+'.json'), exported)
    checked = audit(private, exported)
    cache = exported.get('cache', {})
    if cache:
        assert cache['peakPositions'] <= job['positionCapacity']
        assert cache['peakTransitions'] <= job['transitionCapacity']
    return exported, dict(arm=arm, mode=mode, state=sampler.state,
        completedPlies=sampler.depth, workUnits=sampler.work_units,
        transitions=sampler.transitions, seconds=seconds,
        maxSliceSeconds=max(durations, default=0.), cache=cache, **checked)


def paired(job):
    folder = ROOT/job['folder']
    folder.mkdir(exist_ok=False)
    data = read(ROOT/job['private'])
    private = dict(side=data['side'], observations=data['observations'][:job['ply']+1],
        ownMoves={p:m for p,m in data['ownMoves'].items() if int(p)<=job['ply']}, liveEndpoint=True)
    assert len(private['observations']) == job['ply']+1
    save(folder/'query.json', private)
    exports, rows = {}, {}
    for mode in ('fixed','wall'):
        order = job['fixedOrder'] if mode == 'fixed' else list(reversed(job['fixedOrder']))
        for arm in order:
            exports[(mode,arm)], rows[mode+'-'+arm] = execute(private,job,arm,mode,folder)
    parity = semantic(exports[('fixed','baseline')]) == semantic(exports[('fixed','cache')])
    assert parity, 'Cache changed fixed-work paths, RNG/proposal weights or resampling'
    for arm in ('baseline','cache'):
        timed = exports[('wall',arm)]
        # Completing at either budget must expose identical final semantics.
        if timed['state'] in ('complete','exhausted'):
            assert semantic(timed) == semantic(exports[('fixed',arm)])
        row = rows['wall-'+arm]
        assert row['seconds'] <= job['seconds']+.5
        assert row['maxSliceSeconds'] <= job['sliceSeconds']+.5
    result = dict(id=job['id'], case=job['case'], ply=job['ply'], fixedParity=parity,
        fixedOrder=job['fixedOrder'], cpu=sorted(os.sched_getaffinity(0)), runs=rows)
    save(folder/'summary.json',result)
    return result


def summarize(rows, contracts):
    speedups = [r['runs']['fixed-baseline']['seconds']/r['runs']['fixed-cache']['seconds'] for r in rows]
    complete = {arm:sum(r['runs']['wall-'+arm]['state']=='complete' for r in rows) for arm in ('baseline','cache')}
    same_final = all(r['fixedParity'] for r in rows)
    passes = contracts['passed'] and same_final and statistics.median(speedups) >= 1.5 and complete['cache'] >= complete['baseline']+6
    return dict(mechanicsPassed=contracts['passed'] and same_final,
        medianFixedWorkSpeedup=statistics.median(speedups),
        totalFixedWorkSpeedup=sum(r['runs']['fixed-baseline']['seconds'] for r in rows)/sum(r['runs']['fixed-cache']['seconds'] for r in rows),
        equalTimeComplete=complete, extraComplete=complete['cache']-complete['baseline'],
        componentGatePassed=passes, strengthQualified=False, trainedModel=False,
        interpretation='Consumed-development mechanics and cost comparison only; no playing checkpoint')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);started=time.monotonic()
    try:
        with compute_slot(plan['id']):
            pins={p:sha(ROOT/p) for p in plan['hashes']};assert pins==plan['hashes']
            save(out/'inputs-before.json',pins)
            save(out/'runtime.json',dict(python=sys.version,platform=platform.platform(),
                load=os.getloadavg(),cpus=plan['cpus'],workers=plan['workers'],gpu=False,
                startedAt=datetime.now(timezone.utc).isoformat()))
            contracts=run(plan['contractSeed']);save(out/'contracts.json',contracts)
            (out/'paired').mkdir(exist_ok=False)
            context=multiprocessing.get_context('spawn');queue=context.Queue()
            for cpu in plan['cpus']:queue.put(cpu)
            rows=[]
            with ProcessPoolExecutor(max_workers=plan['workers'],mp_context=context,
                    initializer=initialize,initargs=(queue,)) as pool:
                futures=[pool.submit(paired,j) for j in plan['jobs']]
                for f in as_completed(futures):
                    rows.append(f.result())
                    tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(completed=len(rows),total=len(futures))))
                    tmp.replace(out/'progress.json')
            rows.sort(key=lambda r:r['id']);by_id={r['id']:r for r in rows}
            # Only the parent reads actual replay truth, after all private jobs
            # have exited and all four output sets per query are sealed.
            for job in plan['jobs']:
                folder=ROOT/job['folder'];private=read(folder/'query.json')
                replay=read(ROOT/plan['truthReplays'][job['case']]);truth={}
                for mode in ('fixed','wall'):
                    for arm in ('baseline','cache'):
                        key=mode+'-'+arm
                        truth[key]=truth_audit(private,read(folder/(key+'.json')),replay)
                        by_id[job['id']]['runs'][key].update(truth[key])
                save(folder/'truth-audit.json',truth)
            gate=summarize(rows,contracts)
            save(out/'results.json',rows);save(out/'gate.json',gate)
            after={p:sha(ROOT/p) for p in plan['hashes']};save(out/'inputs-after.json',after);assert after==pins
            save(out/'terminal.json',dict(completed=True,failed=False,provenancePassed=True,
                finishedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started))
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error),traceback=traceback.format_exc(),seconds=time.monotonic()-started))
        raise


if __name__=='__main__':main()
