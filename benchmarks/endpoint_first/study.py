"""Endpoint-first schedule: exact interruption checks and independent phase audit."""
import argparse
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
from benchmarks.weighted_belief.study import generated,events,special
from benchmarks.weighted_belief import reference as ref
from benchmarks.weighted_frontier.native import Frontier
from benchmarks.weighted_frontier.checks import targets,check,monotone

MODES=('breadth','mixed','mass','stream','compact','late','late_recreated','catchup')


def parent_parity(plan,lib,case,model):
    from benchmarks.weighted_belief import reference as ref
    kwargs=dict(repetitions=case.get('repetitions',''),capacity=plan['capacity'])
    with Frontier(ROOT/plan['parentLibrary'],case['fen'],case['side'],model,ROOT/plan['odds'],ROOT/plan['head'],**kwargs) as old, Frontier(lib,case['fen'],case['side'],model,ROOT/plan['odds'],ROOT/plan['head'],**kwargs) as new:
        for event in case['events']:
            old.append(**event);new.append(**event)
        boundaries=0
        while old.pending() or new.pending():
            old.advance(2.,work=37,schedule=4);new.advance(2.,work=37,schedule=4)
            assert old.stats()==new.stats() and old.bounds()==new.bounds() and old.frontier_stats()==new.frontier_stats()
            ref.compare(old.snapshot(),new.snapshot());boundaries+=1
        old.advance(2.,schedule=4);new.advance(2.,schedule=4)
        assert old.stats()==new.stats() and old.frontier_stats()==new.frontier_stats()
        return dict(passed=True,boundaries=boundaries,stats=new.stats(),frontier=new.frontier_stats())


def run_case(plan,lib,case,model):
    from benchmarks.weighted_frontier.delta import Delta
    from benchmarks.weighted_frontier.incremental_checks import Oracle
    import hashlib
    tables=targets(case,model,read(ROOT/plan['odds']),read(ROOT/plan['head'])['weights'])
    parity=parent_parity(plan,lib,case,model)
    results=[]
    for mode in MODES:
        schedule={'breadth':0,'mixed':2,'mass':4}.get(mode,5)
        with Delta(lib,case['fen'],case['side'],model,ROOT/plan['odds'],ROOT/plan['head'],
                   repetitions=case.get('repetitions',''),mass=.25 if mode.startswith('late') else 1.,capacity=plan['capacity']) as n:
            import ctypes as C
            n.lib.qf_recreate_seed.argtypes=[C.c_void_p,C.c_char_p,C.c_char_p,C.c_double]
            n.lib.qf_retired_ahead.argtypes=[C.c_void_p];n.lib.qf_retired_ahead.restype=C.c_size_t
            n.lib.ef_schedule_state.argtypes=[C.c_void_p];n.lib.ef_schedule_state.restype=C.c_char_p
            def schedule_state():
                return dict(zip(('services','catchup','refinement','fairness','current','deepest','oldest','lastDepth','lastKind'),map(int,n.lib.ef_schedule_state(n.ptr).decode().split())))
            recreation=False
            records=0;scale=.25 if mode.startswith('late') else 1.;oracle=Oracle(tables)
            phase={k:0. for k in ('nativeService','readout','oracle','fullSnapshot','write')}
            evidence=ROOT/plan['output']/f"trace-{case['id']}-m{model}-{mode}.jsonl.gz"
            with gzip.open(evidence,'xt') as handle:
                def record(reset=False):
                    nonlocal records
                    tic=time.monotonic()
                    row=dict(**n.changes(),bounds=n.bounds(),stats=n.stats(),frontier=n.frontier_stats(),scale=scale,reset=reset,schedule=schedule_state())
                    phase['readout']+=time.monotonic()-tic
                    from benchmarks.endpoint_first.phase_checks import phase_check
                    phase_check(getattr(record,'previous',None),row,schedule)
                    record.previous=row
                    row['explicitTV']=bool(records%plan['fullReadoutInterval']==0 or not row['stats']['pending'] or reset)
                    tic=time.monotonic();oracle.accept(row);phase['oracle']+=time.monotonic()-tic
                    if row['explicitTV']:
                        tic=time.monotonic();full=n.snapshot();oracle.compare_native_snapshot(full)
                        row['snapshotSha256']=hashlib.sha256(json.dumps([[f,r,v] for (f,r),v in sorted(full.items())],separators=(',',':')).encode()).hexdigest()
                        phase['fullSnapshot']+=time.monotonic()-tic
                    tic=time.monotonic();handle.write(json.dumps(row)+'\n');phase['write']+=time.monotonic()-tic
                    records+=1;assert records<=plan['maxRecords'],'qualification safety bound'
                    assert not row['frontier']['capacityBlocked'],'unexpected mechanics capacity pause'
                def advance():
                    before=(n.stats(),n.bounds(),n.frontier_stats(),schedule_state());n.advance(0.,schedule=schedule)
                    assert before==(n.stats(),n.bounds(),n.frontier_stats(),schedule_state())
                    assert n.changes()==dict(replaceRows=False,deltaRows=[]),'zero-time/readout changed data'
                    tic=time.monotonic();n.advance(2.,work=1,schedule=schedule);phase['nativeService']+=time.monotonic()-tic
                    record()
                for i,event in enumerate(case['events']):
                    n.append(**event);record(reset=True);assert n.stats()['current']==0
                    if mode=='stream':advance()
                    if mode=='compact':
                        while n.pending():advance()
                        total=math.fsum(tables[i+1].values());n.compact()
                        if total:scale=1./total
                        record(reset=True)
                        if total:assert abs(n.stats()['logEvidence']-math.log(total))<1e-10
                if mode=='late_recreated':
                    while n.pending():advance()
                    n.advance(2.,schedule=schedule);record()
                    assert n.stats()['states']==n.stats()['current'] and n.frontier_stats()['retired']>0
                    n.checked(n.lib.qf_recreate_seed(n.ptr,case['fen'].encode(),case.get('repetitions','').encode(),.75))
                    recreation=True;scale=1.;record(reset=True)
                if mode=='late':
                    advance();n.add_seed(case['fen'],.75,case.get('repetitions',''));scale=1.;record(reset=True)
                while n.pending():advance()
                n.advance(2.,schedule=schedule);record()
                result=ref.compare(n.snapshot(),{k:v*scale for k,v in tables[-1].items()})
                results.append(dict(mode=mode,model=model,records=records,stats=n.stats(),frontier=n.frontier_stats(),
                                    phaseSeconds=phase,schedule=schedule_state(),recreatedRetiredSeed=recreation,retiredAhead=n.lib.qf_retired_ahead(n.ptr),fullReadoutChecks=oracle.full_checks,changedEntries=oracle.changed,**result))
    return dict(id=case['id'],checks=results,parentParity=parity)


def capacity_check(lib):
    b=FowBoard();b.push_uci('d2d4');event=dict(view=observation(b,True),own='d2d4',continued=True)
    with Frontier(lib,FowBoard().fen(),True,capacity=1) as n:
        n.append(**event);n.advance(1.,schedule=5)
        assert n.frontier_stats()['capacityBlocked']==1 and n.pending()>0
        assert n.snapshot()=={} and n.bounds()['unresolved']==1.
        before=(n.snapshot(),n.bounds(),n.stats()['transitions'])
        n.advance(1.,schedule=5)
        assert before==(n.snapshot(),n.bounds(),n.stats()['transitions'])
        n.raise_capacity(2);n.advance(1.,schedule=5)
        target=ref.step(ref.initial(FowBoard().fen()),event,True,0,None,None)
        ref.compare(n.snapshot(),target)
        assert not n.pending() and n.frontier_stats()['retired']==1
        assert n.stats()['states']==1 and n.frontier_stats()['peakStates']==2
        try:n.add_seed(FowBoard().fen(),.5)
        except RuntimeError as e:assert 'retirement' in str(e)
        else:raise AssertionError('accepted old mass after retiring its source')
        return dict(passed=True,capacityPausePreservedMass=True,resumedWithoutRerun=True,
                    oldSeedRejectedAfterRetirement=True,stats=n.stats(),frontier=n.frontier_stats())


def main(path):
    plan=read(path)
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan.get('remoteHashes',{})}
        for name,digest in pins.items():assert sha(ROOT/name)==digest,name
        out=ROOT/plan['output'];out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            lib=out/'weighted-frontier.so'
            command=['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/endpoint_first/delta.cpp'),'-o',str(lib)]
            with (out/'build.log').open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
            save(out/'build.json',dict(command=command,binarySha256=sha(lib),compiler=subprocess.check_output(['c++','--version'],text=True)))
            cases=[]
            for seed in plan['seeds']:
                records=generated(seed,plan['plies'])
                for side in (True,False):cases.append(dict(id=f'{seed}-{side}',fen=FowBoard().fen(),side=side,events=events(records,side)))
            for original in plan['special']:
                spec=dict(original)
                if spec.get('warmup'):
                    board=FowBoard(spec['fen']);reps={ref.canonical(board,False):1}
                    for action in spec['warmup']:
                        board.push_uci(action);key=ref.canonical(board,False);reps[key]=reps.get(key,0)+1
                    spec['fen']=ref.canonical(board);spec['repetitions']=ref.encode(reps)
                cases.append(dict(**spec,events=special(spec['fen'],spec['moves'],spec['side'])))
            save(out/'cases.json',cases)
            receipts=[];tasks=[(i,model) for i in range(len(cases)) for model in (0,1)];stopped=threading.Event()
            def lane_worker(lane,tasks):
                rows=[]
                for i,model in tasks:
                    if stopped.is_set():break
                    dest=out/f"case-{cases[i]['id']}-m{model}.json"
                    command=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),
                             '--plan',str(path),'--case',str(i),'--model',str(model)]
                    try:
                        with dest.with_suffix('.log').open('x') as log:
                            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=plan['caseSeconds'],check=True)
                    except BaseException:stopped.set();raise
                    rows.append(read(dest));print(cases[i]['id'],model,'passed',flush=True)
                return rows
            workers=len(hw['lanes'])
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(lane_worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for future in futures:receipts.extend(future.result())
            assert len(receipts)==len(tasks)
            save(out/'capacity.json',capacity_check(lib))
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
            save(out/'artifacts.json',{str(p.relative_to(out)):sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.endpoint_first.review import review
            reviewed=review(path);save(out/'independent-review.json',reviewed)
            save(out/'review.json',dict(passed=True,checks=sum(len(r['checks']) for r in receipts),
                 cases=len(cases),records=sum(c['records'] for r in receipts for c in r['checks']),
                 receipts=receipts,binarySha256=sha(lib),strengthEvidence=False))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--case',type=int);p.add_argument('--model',type=int,choices=(0,1));a=p.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:
        plan=read(a.plan);out=ROOT/plan['output'];case=read(out/'cases.json')[a.case]
        cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        start=time.monotonic();r=run_case(plan,out/'weighted-frontier.so',case,a.model)
        r.update(elapsed=time.monotonic()-start,affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        save(out/f"case-{case['id']}-m{a.model}.json",r)
