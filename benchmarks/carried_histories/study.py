"""Qualify retained importance trajectories before game-scale inference."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import ctypes as C
import copy
import gzip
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
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.study import generated,events,special
from benchmarks.weighted_belief import reference as ref
from benchmarks.frontier_bridge.study import fingerprint
from benchmarks.persistent_bridge.native import Parent,Persistent
from benchmarks.persistent_bridge.study import index,ready,settle
from benchmarks.persistent_bridge.reference import target,check_partition,verify
from benchmarks.carried_histories.native import Bank,project
from benchmarks.carried_histories.reference import check,apply_record,compare


def fresh(plan,case,model,library=None):
    return Parent(library or ROOT/plan['output']/'carried.so',case['fen'],case['side'],model,
                  ROOT/plan['odds'],ROOT/plan['head'],repetitions=case.get('repetitions',''),capacity=plan['capacity'])


def read_gz(path):
    import json
    with gzip.open(path,'rt') as f:return json.load(f)


def save_gz(path,data):
    import json
    with gzip.open(path,'xt') as f:json.dump(data,f)


def pump(bank,sliced,records):
    boundaries=0
    while bank.state()['pending'] or bank.state()['ready']:
        old=bank.state();bank.advance(0.);assert bank.state()==old
        bank.advance(5.,work=1 if sliced else None);boundaries+=1
        row=bank.take()
        if row is not None:records.append(row)
    return boundaries


def cloud(plan,case,model,seed,sliced):
    stages=sorted(set([min(2 if case['side'] else 1,len(case['events'])),
                       min(4 if case['side'] else 3,len(case['events'])),len(case['events'])]))
    records=[];sources=[];boundaries=0
    with fresh(plan,case,model) as n, Bank(n,seed+1) as bank:
        end=0
        for stage_i,depth in enumerate(stages):
            for ev in case['events'][end:depth]:n.append(**ev)
            end=depth;before=fingerprint(n)
            boundaries+=pump(bank,sliced,records);assert fingerprint(n)==before
            settle(n)
            if n.bounds()['current']:
                with Persistent(n,seed+10+stage_i) as sampler:
                    snapshot=index(sampler);rows=[]
                    for _ in range(plan['cohortTrials'][stage_i]):
                        ready(sampler,False);row=sampler.take();assert bank.add(row);rows.append(row)
                    sources.append(dict(snapshot=snapshot,rows=rows,depth=depth))
            bank.compact()
        return dict(sources=sources,records=records,particles=bank.snapshot(),state=bank.state(),boundaries=boundaries)


def interleave(plan,case,model,seed,mode,sliced):
    cut=2 if case['side'] else 1;middle=cut+1;records=[]
    with fresh(plan,case,model) as n, Bank(n,seed+1) as bank:
        for ev in case['events'][:cut]:n.append(**ev)
        settle(n)
        with Persistent(n,seed) as sampler:
            source=index(sampler);inputs=[]
            for _ in range(plan['interleaveParticles']):
                ready(sampler,False);row=sampler.take();assert bank.add(row);inputs.append(row)
        for ev in case['events'][cut:middle]:n.append(**ev)
        if mode=='partial':
            while not (bank.state()['phase']==3 and bank.state()['scanCursor']>=1):
                assert not bank.state()['ready'];bank.advance(5.,work=1)
        else:
            while not bank.state()['ready']:bank.advance(5.,work=1 if sliced else None)
            peek=n.lib.cb_peek;peek.argtypes=[C.c_void_p];peek.restype=C.c_char_p
            import json
            records.append(json.loads(peek(bank.ptr)))
        partial=bank.state();saved=bank.snapshot()
        for ev in case['events'][middle:]:n.append(**ev)
        settle(n) # Shared exact parent normalization must not change copied paths.
        assert bank.take() is None,'stale completion escaped new evidence'
        before=fingerprint(n);boundaries=pump(bank,sliced,records);assert fingerprint(n)==before
        return dict(source=source,inputs=inputs,records=records,partial=partial,saved=saved,
                    particles=bank.snapshot(),state=bank.state(),boundaries=boundaries)


def check_cloud(result,case,model,odds,head,plan):
    cache={};table={};trial=0;limits=[]
    # Fresh source cohorts are interleaved with propagation by target endpoint.
    by_depth=defaultdict(list)
    for row in result['records']:by_depth[row['targetDepth']].append(row)
    for group in result['sources']:
        depth=group['depth']
        for row in by_depth.pop(depth,[]):check(row,case,model,odds,head,cache);apply_record(table,row)
        prefix=dict(case,events=case['events'][:depth]);snapshot=group['snapshot']
        check_partition(snapshot,prefix,model,odds,head)
        upper=math.exp(snapshot['logEvidence'])*math.fsum(p['mass'] for p in snapshot['parts'])
        for row in group['rows']:
            verify(row,snapshot,prefix,model,odds,head,cache={})
            if row['globalLogWeight'] is not None:table[trial]={k:row[k] for k in ('fen','repetitions','depth','globalLogWeight')};table[trial]['id']=trial
            limits.append(upper);trial+=1
    for depth in sorted(by_depth):
        for row in by_depth[depth]:check(row,case,model,odds,head,cache);apply_record(table,row)
    compare(table,result['particles']);assert result['state']['trials']==trial
    assert not result['state']['pending'] and result['state']['live']==len(table)
    gold=target(case,model,odds,head);sums=defaultdict(float)
    for p in table.values():sums[p['fen'],p['repetitions']]+=math.exp(p['globalLogWeight'])
    assert sums.keys()<=gold.keys()
    tolerance=math.sqrt(math.fsum(v*v for v in limits)*math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/2)/max(1,trial)
    error=max([abs(math.fsum(sums.values())/max(1,trial)-math.fsum(gold.values()))]+
              [abs(sums.get(k,0.)/max(1,trial)-v) for k,v in gold.items()])
    assert error<=tolerance+1e-12,(error,tolerance)
    projection=project(result['particles'],len(case['events']),trial)
    assert projection['complete'] and math.isclose(projection['estimateMass'],math.fsum(sums.values())/max(1,trial),rel_tol=1e-10,abs_tol=1e-13)
    return dict(trials=trial,live=len(table),records=len(result['records']),massError=error,tolerance=tolerance,
                targetStates=len(gold),projectedStates=len(projection['boards']),ess=projection['ess'])


def contracts(plan,case,model,seed):
    with fresh(plan,case,model) as n,Bank(n,seed,capacity=0) as bank:
        row=dict(fen=case['fen'],repetitions='',targetDepth=0,globalLogWeight=0.)
        # Read the exact initial context rather than inventing repetition keys.
        ((fen,reps),_),=n.snapshot().items();row.update(fen=fen,repetitions=reps)
        old=bank.state();assert not bank.add(row) and bank.state()==old
        bank.grant(1);assert bank.add(row)
        old=bank.state();assert not bank.add(row) and bank.state()==old
        bank.grant(2);assert bank.add(row)
        zero=dict(row,globalLogWeight=None);assert bank.add(zero)
        state=bank.state();assert state['trials']==3 and state['live']==2
        for ev in case['events'][:1]:n.append(**ev)
        # Sync records the legitimate append before testing an illicit mutation.
        bank.snapshot();f=n.lib.cb_identity_faults;f.argtypes=[C.c_void_p];f.restype=C.c_int;assert f(bank.ptr)==2
        for op in (lambda:bank.grant(1),lambda:n.add_seed(fen,1.,reps),n.close,
                   lambda:bank.add(row),lambda:bank.advance(-1.)):
            try:op()
            except (RuntimeError,ValueError):pass
            else:raise AssertionError('invalid bank operation accepted')
        records=[];pump(bank,True,records);before=bank.snapshot();bank.compact();assert bank.snapshot()==before
    # Unequal cohort counts and rejected trials affect the unnormalized estimate.
    rows=[dict(id=0,fen='a',depth=4,globalLogWeight=math.log(.2)),dict(id=3,fen='b',depth=4,globalLogWeight=math.log(.8))]
    q=project(rows,4,5);assert math.isclose(q['estimateMass'],.2)
    assert not project(rows,6,5)['complete'] and not project(rows,6,5)['boards']
    return dict(passed=True,capacityRefusals=2,identityRefusals=2,invalidOperations=5,normalizerFixture=True)


def run_case(plan,i,model):
    out=ROOT/plan['output'];case=read(out/'cases.json')[i]
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights'];seed=plan['sampleSeed']+100*i+10*model
    parity=0
    with fresh(plan,case,model) as n,fresh(plan,case,model,ROOT/plan['parentLibrary']) as old:
        for ev in case['events']:n.append(**ev);old.append(**ev)
        n.advance(5.,work=17,schedule=5);old.advance(5.,work=17,schedule=5)
        assert fingerprint(n)==fingerprint(old)
        if n.bounds()['upper']:
            with Persistent(n,seed) as a,Persistent(old,seed) as b:
                for _ in range(plan['parityTrials']):
                    ready(a,False);ready(b,False);assert a.take()==b.take();parity+=1
    a=cloud(plan,case,model,seed,False);b=cloud(plan,case,model,seed,True)
    assert {k:v for k,v in a.items() if k!='boundaries'}=={k:v for k,v in b.items() if k!='boundaries'}
    summary=check_cloud(a,case,model,odds,head,plan);save_gz(out/f'cloud-{i:02}-m{model}.json.gz',a)
    contract=contracts(plan,case,model,seed+2);streams=[]
    if case.get('generated'):
        for mode in ('partial','unread'):
            for j in range(plan['interleaveSeeds']):
                x=interleave(plan,case,model,seed+10000+j,mode,False);y=interleave(plan,case,model,seed+10000+j,mode,True)
                assert {k:v for k,v in x.items() if k!='boundaries'}=={k:v for k,v in y.items() if k!='boundaries'}
                x.update(mode=mode,slicedBoundaries=y['boundaries']);streams.append(x)
    save_gz(out/f'streams-{i:02}-m{model}.json.gz',streams)
    return dict(case=i,model=model,cloud=summary,contracts=contract,streams=len(streams),boundaries=b['boundaries'],parityTrials=parity)


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan.get('remoteHashes',{})}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            cmd=['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/carried_histories/diagnostic.cpp'),'-o',str(out/'carried.so')]
            with (out/'build.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
            save(out/'build.json',dict(command=cmd,binarySha256=sha(out/'carried.so')))
            cases=[]
            for seed in plan['seeds']:
                records=generated(seed,plan['plies'])
                for side in (True,False):cases.append(dict(id=f'{seed}-{side}',generated=True,fen=FowBoard().fen(),side=side,events=events(records,side)))
            for original in plan['special']:
                spec=dict(original)
                if spec.get('warmup'):
                    board=FowBoard(spec['fen']);reps={ref.canonical(board,False):1}
                    for move in spec['warmup']:
                        board.push_uci(move);key=ref.canonical(board,False);reps[key]=reps.get(key,0)+1
                    spec['fen']=ref.canonical(board);spec['repetitions']=ref.encode(reps)
                cases.append(dict(**spec,events=special(spec['fen'],spec['moves'],spec['side'])))
            save(out/'cases.json',cases);tasks=[(i,m) for i in range(len(cases)) for m in (0,1)]
            stop=threading.Event();receipts=[]
            def worker(lane,chunk):
                result=[]
                for i,m in chunk:
                    if stop.is_set():break
                    dest=out/f'result-{i:02}-m{m}.json'
                    cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--model',str(m)]
                    try:
                        with dest.with_suffix('.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=plan['caseSeconds'])
                    except BaseException:stop.set();raise
                    result.append(read(dest));print('closed',i,m,flush=True)
                return result
            workers=len(hw['lanes'])
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for f in futures:receipts.extend(f.result())
            assert len(receipts)==len(tasks)
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.carried_histories.review import review
            save(out/'review.json',review(path))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case',type=int);p.add_argument('--model',type=int)
    a=p.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:
        plan=read(a.plan);cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        started=time.monotonic();record=run_case(plan,a.case,a.model)
        record.update(elapsed=time.monotonic()-started,affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        save(ROOT/plan['output']/f'result-{a.case:02}-m{a.model}.json',record)
