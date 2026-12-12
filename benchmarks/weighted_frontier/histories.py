"""Prospective cost/support diagnostic on archived authentic private histories.

The forecast child gets only private views, our actions and ordinary clock
allowances. Adjudication opens referee data after all forecasts are sealed.
"""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import math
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
from benchmarks.weighted_belief.projection import Projected
from benchmarks.weighted_frontier.native import Frontier
from benchmarks.weighted_belief.histories import private_case


class Measured(Projected):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        import ctypes as C
        self.lib.wb_mass_bounds.argtypes=[C.c_void_p];self.lib.wb_mass_bounds.restype=C.c_char_p

    def bounds(self):
        return dict(zip(('current','unresolved','upper','distanceBound'),map(float,self.lib.wb_mass_bounds(self.ptr).decode().split())))


class NewFrontier(Measured):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        import ctypes as C
        self.lib.wb_frontier_stats.argtypes=[C.c_void_p];self.lib.wb_frontier_stats.restype=C.c_char_p

    def frontier_stats(self):
        return dict(zip(('retired','peakStates','retiredDepth','capacityBlocked'),map(int,self.lib.wb_frontier_stats(self.ptr).decode().split())))


def write_gz(path,value):
    with gzip.open(path,'xt') as f:json.dump(value,f)


def read_gz(path):
    with gzip.open(path,'rt') as f:return json.load(f)


def qualify_projection(plan,lib):
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.weighted_belief import reference as ref
    receipts=[]
    for seed in plan['preflightSeeds']:
        records=generated(seed,4)
        for side in (True,False):
            for arm,klass in (('old',Measured),('frontier',NewFrontier)):
                transcript=events(records[:4 if side else 3],side)
                table=ref.initial(FowBoard().fen())
                for event in transcript:table=ref.step(table,event,side,1,read(ROOT/plan['odds']),read(ROOT/plan['head'])['weights'])
                with klass(lib.parent/(arm+'.so'),FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head']) as n:
                    for event in transcript:n.append(**event)
                    while n.pending():
                        n.advance(.1,work=37,schedule=2 if arm=='old' else 4)
                        from benchmarks.weighted_frontier.checks import check
                        check(dict(rows=[[f,r,v] for (f,r),v in n.snapshot().items()],bounds=n.bounds(),stats=n.stats()),table)
                    full=n.snapshot();expected=defaultdict(float)
                    for (fen,_),mass in full.items():expected[fen]+=mass
                    actual=n.projection();ref.compare(actual,dict(expected))
                    from benchmarks.weighted_frontier.history_metrics import Metrics,python_summary,compare
                    view=transcript[-1]['view'];m=Metrics(lib.parent/'metrics.so')
                    scored=compare(m.summarize(actual,view,side),python_summary(actual,view,side))
                    receipts.append(dict(seed=seed,side=side,arm=arm,states=len(full),boards=len(actual),metrics=scored))
    return dict(passed=True,checks=receipts)


def forecast(plan,index,arm):
    out=ROOT/plan['output'];case=read(out/f'private-{index:02}.json')
    budget=plan['resources']['rssGateGiB']*1024**3
    resource.setrlimit(resource.RLIMIT_AS,(budget,budget))
    side=case['side']=='white';consumed=0;rows=[];refusal=None
    klass=Measured if arm=='old' else NewFrontier
    with klass(out/(arm+'.so'),FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
        assert observation(FowBoard(),side)==case['initialView']
        for turn in case['turns']:
            ply=turn['ply'];start=time.monotonic();allowance=turn['seconds']
            query=ply>=8 and (ply-int(not side))%8==0
            row=dict(ply=ply,allowance=allowance,query=query,refusal=refusal)
            if refusal:
                row.update(current=0,pending=None,complete=False,seconds=0.,projectionSeconds=0.)
                rows.append(row);continue
            try:
                while consumed<ply:n.append(**case['events'][consumed]);consumed+=1
                remaining=max(0.,allowance*(1.-plan['readoutReserveFraction'])-(time.monotonic()-start))
                n.advance(remaining,schedule=2 if arm=='old' else 4)
                stats=n.stats()
                if not n.pending():n.compact()
                row.update(current=stats['current'],pending=stats['pending'],complete=stats['pending']==0,
                           stats=n.stats(),bounds=n.bounds(),projectionSeconds=0.,
                           frontier=n.frontier_stats() if arm=='frontier' else None)
                row['seconds']=time.monotonic()-start
                if query:
                    t=time.monotonic();boards=n.projection();row['projectionSeconds']=time.monotonic()-t
                    row['boards']=boards
                if row['complete'] and not row['current']:
                    raise RuntimeError('completed private belief is contradictory')
            except RuntimeError as error:
                if 'capacity exhausted' not in str(error):raise
                # An explicit design resource limit is an inference failure,
                # not a silently successful truncated distribution or a retry.
                refusal='state_capacity';row.update(refusal=refusal,current=0,pending=None,complete=False,
                    seconds=time.monotonic()-start,projectionSeconds=0.,stats=n.stats())
            rows.append(row)
    result=dict(case=index,arm=arm,rows=rows,affinity=sorted(os.sched_getaffinity(0)),
                peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    path=out/f'forecast-{index:02}-{arm}.json.gz';write_gz(path,result)
    return result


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
                with (out/(arm+'-build.log')).open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
                builds[arm]=dict(command=command,binarySha256=sha(lib))
            save(out/'build.json',dict(libraries=builds,compiler=subprocess.check_output(['c++','--version'],text=True)))
            save(out/'preflight.json',qualify_projection(plan,out/'frontier.so'))
            for i,spec in enumerate(plan['cases']):
                save(out/f'private-{i:02}.json',private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']))
            tasks=[(i,arm) for i in range(len(plan['cases'])) for arm in ('old','frontier')]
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
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.name.startswith(('forecast-','private-'))})
            from benchmarks.weighted_frontier.history_review import review
            result=review(path)
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
            save(out/'review.json',result)
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--case',type=int);parser.add_argument('--arm',choices=('old','frontier'))
    a=parser.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:forecast(read(a.plan),a.case,a.arm)
