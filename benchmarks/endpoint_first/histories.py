"""Matched-budget private histories: mass priority versus endpoint-first catch-up."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_frontier.histories import write_gz,read_gz
from benchmarks.weighted_belief.histories import private_case
from benchmarks.endpoint_first.control import EndpointFrontier as ElasticFrontier,admission,serve,memory


def qualify_projection(plan,out):
    from collections import defaultdict
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.weighted_belief import reference as ref
    from benchmarks.weighted_frontier.checks import check
    from benchmarks.weighted_frontier.history_metrics import Metrics,python_summary,compare
    receipts=[]
    for seed in plan['preflightSeeds']:
        records=generated(seed,4)
        for side in (True,False):
            transcript=events(records[:4 if side else 3],side)
            target=ref.initial(FowBoard().fen())
            for event in transcript:
                target=ref.step(target,event,side,1,read(ROOT/plan['odds']),read(ROOT/plan['head'])['weights'])
            for arm in ('mass','catchup'):
                with ElasticFrontier(out/(arm+'.so'),FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head']) as n:
                    for event in transcript:n.append(**event)
                    while n.pending():
                        n.advance(.1,work=37,schedule=5 if arm=='catchup' else 4)
                        check(dict(rows=[[f,r,v] for (f,r),v in n.snapshot().items()],bounds=n.bounds(),stats=n.stats()),target)
                    full=n.snapshot();ref.compare(full,target);expected=defaultdict(float)
                    for (fen,_),mass in full.items():expected[fen]+=mass
                    actual=n.projection();ref.compare(actual,dict(expected))
                    view=transcript[-1]['view'];metrics=Metrics(out/'metrics.so')
                    scored=compare(metrics.summarize(actual,view,side),python_summary(actual,view,side))
                    receipts.append(dict(seed=seed,side=side,arm=arm,states=len(full),boards=len(actual),metrics=scored))
    return dict(passed=True,checks=receipts)


def qualify_allocation(plan,library,schedule):
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.weighted_belief import reference as ref
    receipts=[]
    for seed in plan['allocationSeeds']:
        records=generated(seed,4)
        for side in (True,False):
            transcript=events(records[:4 if side else 3],side)
            table=ref.initial(FowBoard().fen())
            for event in transcript:
                table=ref.step(table,event,side,1,read(ROOT/plan['odds']),read(ROOT/plan['head'])['weights'])
            with ElasticFrontier(library,FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=1) as n:
                for event in transcript:n.append(**event)
                before=(n.snapshot(),n.bounds(),n.counters())
                serve(n,time.monotonic(),True,plan['serviceMemoryBytes'],plan['sliceSeconds'],schedule)
                assert before==(n.snapshot(),n.bounds(),n.counters()),'zero deadline changed frontier'
                grants=0;blocked=0;deadline=time.monotonic()+120
                while n.pending():
                    assert time.monotonic()<deadline,'allocation qualification watchdog'
                    n.advance(.05,work=37,schedule=schedule)
                    if n.frontier_stats()['capacityBlocked']:
                        blocked+=1;before=(n.snapshot(),n.bounds(),n.counters())
                        denied=serve(n,time.monotonic()+.05,True,1,plan['sliceSeconds'],schedule)
                        assert denied['stop']=='memory_budget' and not denied['growth']
                        assert before==(n.snapshot(),n.bounds(),n.counters()),'denial lost progress'
                        request=admission(n.counters(),memory(),plan['serviceMemoryBytes'])
                        assert request['allowed']
                        n.raise_capacity(request['nextCapacity']);grants+=1
                        assert before[:2]==(n.snapshot(),n.bounds()),'allocation changed distribution'
                ref.compare(n.snapshot(),table)
                assert grants>1 and blocked==grants
                receipts.append(dict(seed=seed,side=side,grants=grants,final=n.counters(),storage=n.storage()))
    fake=dict(states=100,capacity=100)
    assert admission(fake,dict(resident=1000,virtual=2000),4000)['nextCapacity']==125
    assert not admission(fake,dict(resident=1000,virtual=4000),4000)['allowed']
    assert not admission(fake,dict(resident=4000,virtual=1000),4000)['allowed']
    return dict(passed=True,checks=receipts,denialPreservesWork=True,zeroDeadlinePreservesWork=True)


def forecast(plan,index,arm):
    out=ROOT/plan['output'];case=read(out/f'private-{index:02}.json')
    hard=int(plan['resources']['rssGateGiB']*1024**3);resource.setrlimit(resource.RLIMIT_AS,(hard,hard))
    side=case['side']=='white';consumed=0;rows=[]
    with ElasticFrontier(out/(arm+'.so'),FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
        assert observation(FowBoard(),side)==case['initialView']
        for turn in case['turns']:
            start=time.monotonic();ply=turn['ply'];allowance=turn['seconds']
            query=ply>=8 and (ply-int(not side))%8==0
            while consumed<ply:n.append(**case['events'][consumed]);consumed+=1
            service=serve(n,start+allowance*(1-plan['readoutReserveFraction']),True,
                          plan['serviceMemoryBytes'],plan['sliceSeconds'],5 if arm=='catchup' else 4)
            complete=not n.pending()
            if complete:n.compact()
            row=dict(ply=ply,allowance=allowance,query=query,current=n.stats()['current'],
                     pending=n.pending(),complete=complete,stats=n.stats(),bounds=n.bounds(),
                     frontier=n.frontier_stats(),service=service,projectionSeconds=0.)
            row['depths']=n.depths()
            if arm=='catchup':
                import ctypes as C
                n.lib.qf_retirement.argtypes=[C.c_void_p];n.lib.qf_retirement.restype=C.c_char_p
                row['retirement']=dict(zip(('retiredAhead','quiescent'),map(int,n.lib.qf_retirement(n.ptr).decode().split())))
                n.lib.ef_schedule_state.argtypes=[C.c_void_p];n.lib.ef_schedule_state.restype=C.c_char_p
                row['schedule']=dict(zip(('services','catchup','refinement','fairness','current','deepest','oldest','lastDepth','lastKind'),map(int,n.lib.ef_schedule_state(n.ptr).decode().split())))
            row['seconds']=time.monotonic()-start
            if complete and not row['current']:raise RuntimeError('completed private belief is contradictory')
            if query:
                t=time.monotonic();boards=n.projection();row['projectionSeconds']=time.monotonic()-t
                name=f'projection-{index:02}-{arm}-{ply:03}.json.gz';row['boardsPath']=name
                row['readoutMemory']=memory()
                # Evidence serialization is outside the inference allowance and
                # receives no feedback. Both arms release it before the next turn.
                write_gz(out/name,boards);del boards
            rows.append(row)
        storage=n.storage();final_memory=memory()
    result=dict(case=index,arm=arm,rows=rows,affinity=sorted(os.sched_getaffinity(0)),
                peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                finalStorageEstimate=storage,finalMemory=final_memory)
    write_gz(out/f'forecast-{index:02}-{arm}.json.gz',result)


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan['remoteHashes']}
        for name,digest in pins.items():assert sha(ROOT/name)==digest,name
        out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            assert read(ROOT/plan['qualification'])['passed']
            builds={}
            for arm,source in plan['libraries'].items():
                lib=out/(arm+'.so');command=['c++','-O3','-std=c++17','-shared','-fPIC',str(ROOT/source),'-o',str(lib)]
                with (out/(arm+'-build.log')).open('x') as log:
                    subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
                builds[arm]=dict(command=command,binarySha256=sha(lib))
            save(out/'build.json',dict(libraries=builds,compiler=subprocess.check_output(['c++','--version'],text=True)))
            save(out/'preflight.json',qualify_projection(plan,out))
            save(out/'allocation-preflight.json',{arm:qualify_allocation(plan,out/(arm+'.so'),5 if arm=='catchup' else 4) for arm in ('mass','catchup')})
            for i,spec in enumerate(plan['cases']):
                save(out/f'private-{i:02}.json',private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']))
            tasks=[(i,arm) for i in range(len(plan['cases'])) for arm in ('mass','catchup')]
            stopped=threading.Event();workers=len(hw['lanes']);receipts=[]
            def worker(lane,tasks):
                done=[]
                for i,arm in tasks:
                    if stopped.is_set():break
                    command=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--arm',arm]
                    try:
                        with (out/f'forecast-{i:02}-{arm}.log').open('x') as log:
                            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=plan['caseSeconds'],check=True)
                        done.append((i,arm));print('closed',i,arm,flush=True)
                    except BaseException:stopped.set();raise
                return done
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for f in futures:receipts.extend(f.result())
            assert sorted(receipts)==sorted(tasks)
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.name.startswith(('forecast-','private-','projection-'))})
            from benchmarks.endpoint_first.history_review import review
            result=review(path)
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
            save(out/'review.json',result)
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--case',type=int);parser.add_argument('--arm',choices=('mass','catchup'))
    a=parser.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:forecast(read(a.plan),a.case,a.arm)
