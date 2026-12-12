"""Private-history qualification. Audit truth is opened only after sealing."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import resource
import shutil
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
from benchmarks.weighted_belief.histories import private_case,write_gz
from benchmarks.endpoint_first.histories import qualify_allocation
from benchmarks.persistent_bridge.native import Persistent
from benchmarks.persistent_bridge.control import LiveParent,Accumulator,update,memory


def private_only(case):
    return dict(case,turns=[dict(ply=t['ply'],seconds=t['seconds']) for t in case['turns']])


def preflight(plan,out):
    import math
    from collections import defaultdict
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.weighted_belief import reference as ref
    from benchmarks.weighted_frontier.history_metrics import Metrics,python_summary,compare
    from benchmarks.persistent_bridge.reference import verify
    from benchmarks.persistent_bridge.study import index,ready
    records=[];odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    evaluator=Metrics(out/'metrics.so')
    for seed in plan['preflightSeeds']:
        game=generated(seed,4)
        for side in (True,False):
            history=events(game[:4 if side else 3],side)
            case=dict(fen=FowBoard().fen(),side=side,events=history)
            gold=ref.initial(case['fen'])
            for event in history:gold=ref.step(gold,event,side,1,odds,head)
            with LiveParent(out/'bridge.so',case['fen'],side,1,ROOT/plan['odds'],ROOT/plan['head']) as n:
                for event in history:n.append(**event)
                while n.pending():n.advance(.1,schedule=5)
                ref.compare(n.snapshot(),gold);expected=defaultdict(float)
                for (fen,_),mass in gold.items():expected[fen]+=mass
                ref.compare(n.projection(),dict(expected));n.compact()
                exact=n.projection();view=history[-1]['view']
                compare(evaluator.summarize(exact,view,side),python_summary(exact,view,side))
                with Persistent(n,seed) as s:
                    snap=index(s);acc=Accumulator();independent=defaultdict(float);weights=[]
                    for _ in range(64):
                        ready(s,True);row=s.take();_,weight=verify(row,snap,case,1,odds,head)
                        acc.add(row,len(history));independent[row['fen']]+=weight;weights.append(weight)
                    actual={k:v*math.exp(acc.scale) for k,v in acc.mass.items()}
                    ref.compare(actual,dict(independent))
                    assert math.isclose(acc.stats()['ess'],math.fsum(weights)**2/math.fsum(w*w for w in weights),rel_tol=1e-10)
                    compare(evaluator.summarize(acc.mass,view,side),python_summary(acc.mass,view,side))
                records.append(dict(seed=seed,side=side,states=len(gold),draws=64,passed=True))
    # A different global normalization per sample must not alter the sum.
    acc=Accumulator()
    for value in (-1000.,-998.,-999.):
        acc.add(dict(targetDepth=2,depth=2,globalLogWeight=value,fen='fixture'),2)
    assert math.isclose(acc.sum,1.+math.exp(-1.)+math.exp(-2.),rel_tol=1e-12)
    try:acc.add(dict(targetDepth=1,depth=1,globalLogWeight=0.,fen='stale'),2)
    except AssertionError:pass
    else:raise AssertionError('stale projected sample accepted')
    return dict(passed=True,checks=records,globalScaleAccumulator=True,staleSampleRefused=True)


def forecast(plan,i,arm):
    out=ROOT/plan['output'];case=read(out/f'private-{i:02}.json');side=case['side']=='white'
    cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
    consumed=0;rows=[]
    with LiveParent(out/'bridge.so',FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
        assert observation(FowBoard(),side)==case['initialView']
        s=Persistent(n,plan['sampleSeed']+i) if arm=='sampled' else None
        try:
            for turn in case['turns']:
                start=time.monotonic();ply=turn['ply'];query=ply>=8 and (ply-int(not side))%8==0
                boards,trials,row=update(n,s,case['events'][consumed:ply],ply,start,turn['seconds'],plan,query)
                consumed=ply;row.update(ply=ply,query=query)
                if query:
                    name=f'projection-{i:02}-{arm}-{ply:03}.json.gz';row['boardsPath']=name;write_gz(out/name,boards)
                    if arm=='sampled':
                        name=f'trials-{i:02}-{ply:03}.json.gz';row['trialsPath']=name;write_gz(out/name,trials)
                rows.append(row);del boards,trials
            storage=n.storage();usage=memory()
        finally:
            if s:s.close()
    write_gz(out/f'forecast-{i:02}-{arm}.json.gz',dict(case=i,arm=arm,rows=rows,
        affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        finalStorage=storage,finalMemory=usage))


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan['remoteHashes']}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        assert read(ROOT/plan['qualification'])['passed']
        out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            shutil.copyfile(ROOT/plan['library'],out/'bridge.so')
            cmd=['c++','-O3','-std=c++17','-shared','-fPIC',str(ROOT/'benchmarks/weighted_frontier/history_metrics.cpp'),'-o',str(out/'metrics.so')]
            with (out/'build.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
            save(out/'build.json',dict(command=cmd,libraries={name:sha(out/name) for name in ('bridge.so','metrics.so')}))
            save(out/'preflight.json',preflight(plan,out))
            save(out/'allocation-preflight.json',qualify_allocation(plan,out/'bridge.so',5))
            for i,spec in enumerate(plan['cases']):
                save(out/f'private-{i:02}.json',private_only(private_case(ROOT/spec['folder'],spec['side'],plan['maxPly'])))
            tasks=[(i,arm) for i in range(len(plan['cases'])) for arm in ('exact','sampled')]
            stop=threading.Event();receipts=[];workers=len(hw['lanes'])
            def worker(lane,chunk):
                done=[]
                for i,arm in chunk:
                    if stop.is_set():break
                    cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--arm',arm]
                    try:
                        with (out/f'forecast-{i:02}-{arm}.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=plan['caseSeconds'])
                    except BaseException:stop.set();raise
                    done.append((i,arm));print('closed',i,arm,flush=True)
                return done
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for f in futures:receipts.extend(f.result())
            assert sorted(receipts)==sorted(tasks)
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.persistent_bridge.history_review import review
            save(out/'review.json',review(path))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case',type=int);p.add_argument('--arm',choices=('exact','sampled'))
    a=p.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:forecast(read(a.plan),a.case,a.arm)
