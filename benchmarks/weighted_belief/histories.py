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


def write_gz(path,value):
    with gzip.open(path,'xt') as f:json.dump(value,f)


def read_gz(path):
    with gzip.open(path,'rt') as f:return json.load(f)


def private_case(folder,side,max_ply):
    replay=read(folder/'replay.json')
    name='candidate' if side==read(folder/'spec.json')['color'] else 'opponent'
    telemetry=[json.loads(t) for t in (folder/(name+'.jsonl')).read_text().splitlines()]
    events=[e for e in replay['protocol']['events'] if e['side']==side]
    views=[e['text'] for e in events if e['direction']=='input' and len(e['text'])==64]
    moves=[e['text'][5:] for e in events if e['direction']=='output' and e['text'].startswith('move ')]
    assert [r['move'] for r in telemetry]==moves
    assert [r['ply'] for r in telemetry]==list(range(int(side=='black'),len(views),2))
    # Every update event is a private observation; opponent moves are absent.
    our={r['ply']:r['move'] for r in telemetry}
    turns=[dict(ply=r['ply'],seconds=.35*r['budgetSeconds'],baseline=r['roots'])
           for r in telemetry if r['ply']<=max_ply]
    private=[dict(view=view,own=our.get(i-1,''),continued=True) for i,view in enumerate(views[1:],1)]
    return dict(side=side,initialView=views[0],events=private[:max_ply],turns=turns)


def qualify_projection(plan,lib):
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.weighted_belief import reference as ref
    receipts=[]
    for seed in plan['preflightSeeds']:
        records=generated(seed,6)
        for side in (True,False):
            for model in (0,1):
                with Projected(lib,FowBoard().fen(),side,model,ROOT/plan['odds'],ROOT/plan['head']) as n:
                    for event in events(records,side):n.append(**event)
                    while n.pending():n.advance(.1)
                    full=n.snapshot();expected=defaultdict(float)
                    for (fen,_),mass in full.items():expected[fen]+=mass
                    actual=n.projection();ref.compare(actual,dict(expected))
                    receipts.append(dict(seed=seed,side=side,model=model,states=len(full),boards=len(actual)))
    return dict(passed=True,checks=receipts)


def forecast(plan,index,model):
    out=ROOT/plan['output'];case=read(out/f'private-{index:02}.json')
    budget=plan['resources']['rssGateGiB']*1024**3
    resource.setrlimit(resource.RLIMIT_AS,(budget,budget))
    side=case['side']=='white';consumed=0;rows=[];refusal=None
    with Projected(out/'projection.so',FowBoard().fen(),side,model,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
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
                remaining=max(0.,allowance-(time.monotonic()-start))
                n.advance(remaining)
                stats=n.stats()
                if not n.pending():n.compact()
                row.update(current=stats['current'],pending=stats['pending'],complete=stats['pending']==0,
                           seconds=time.monotonic()-start,stats=n.stats(),projectionSeconds=0.)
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
    result=dict(case=index,model=model,rows=rows,affinity=sorted(os.sched_getaffinity(0)),
                peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    path=out/f'forecast-{index:02}-model{model}.json.gz';write_gz(path,result)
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
            lib=out/'projection.so'
            command=['c++','-O3','-std=c++17','-shared','-fPIC',str(Path(__file__).with_name('projection.cpp')),'-o',str(lib)]
            with (out/'build.log').open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
            save(out/'build.json',dict(command=command,binarySha256=sha(lib),compiler=subprocess.check_output(['c++','--version'],text=True)))
            save(out/'preflight.json',qualify_projection(plan,lib))
            for i,spec in enumerate(plan['cases']):
                save(out/f'private-{i:02}.json',private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']))
            tasks=[(i,model) for i in range(len(plan['cases'])) for model in (0,1)]
            stopped=threading.Event();workers=len(hw['lanes']);receipts=[]
            def worker(lane,tasks):
                done=[]
                for i,model in tasks:
                    if stopped.is_set():break
                    command=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--model',str(model)]
                    try:
                        with (out/f'forecast-{i:02}-model{model}.log').open('x') as log:
                            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=plan['caseSeconds'],check=True)
                        done.append((i,model));print('closed',i,model,flush=True)
                    except BaseException:stopped.set();raise
                return done
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for f in futures:receipts.extend(f.result())
            assert sorted(receipts)==tasks
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.name.startswith(('forecast-','private-'))})
            from benchmarks.weighted_belief.history_review import review
            result=review(path)
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
            save(out/'review.json',result)
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--case',type=int);parser.add_argument('--model',type=int,choices=(0,1))
    a=parser.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:forecast(read(a.plan),a.case,a.model)
