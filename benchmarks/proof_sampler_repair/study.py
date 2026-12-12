"""Preregistered exact-reference qualification; never imported by a player."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import copy
import ctypes as C
import gzip
import json
import math
import os
from pathlib import Path
import resource
import signal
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
from benchmarks.persistent_bridge.study import settle,ready as legacy_ready
from benchmarks.persistent_bridge.reference import target,check_partition
from benchmarks.proof_sampler.native import Proposal
from benchmarks.proof_sampler_repair import reference as audit


def fresh(plan,case,model,library=None):
    return Parent(library or ROOT/plan['output']/'proof.so',case['fen'],case['side'],model,
                  ROOT/plan['odds'],ROOT/plan['head'],repetitions=case.get('repetitions',''),capacity=plan['capacity'])


def index(s,snapshots):
    while s.state()['phase'] in (0,6):s.advance(5.,work=1)
    state=s.state();assert state['phase'] in (1,7)
    snapshot=dict(parts=s.partition(),endpoint=s.owner.stats()['events'],logEvidence=s.owner.stats()['logEvidence'])
    generation=state['treeGeneration'];assert generation not in snapshots or snapshots[generation]==snapshot
    snapshots[generation]=snapshot
    return snapshot


def ready(s,sliced):
    calls=0;maximum=0.
    while not s.state()['ready'] and not s.state()['exhausted']:
        old=s.state();s.advance(0.);assert old==s.state()
        before=time.monotonic();s.advance(5.,work=1 if sliced else None)
        maximum=max(maximum,time.monotonic()-before);calls+=1
    return calls,maximum


def draw(s,snapshots,sliced):
    if s.state()['phase'] in (0,6):index(s,snapshots)
    calls,maximum=ready(s,sliced)
    return s.take() if s.state()['ready'] else None,calls,maximum


def static(plan,case,model,seed,work,sliced,limit):
    with fresh(plan,case,model) as n:
        for event in case['events']:n.append(**event)
        if work=='complete':settle(n)
        elif work:n.advance(5.,work=work,schedule=5)
        with Proposal(n,seed,True,limit) as s:
            before=fingerprint(n);snapshots={};index(s,snapshots)
            rows=[];calls=0;maximum=0.
            for _ in range(plan['trials']):
                row,c,m=draw(s,snapshots,sliced);calls+=c;maximum=max(maximum,m)
                if row is None:break
                rows.append(row)
            assert fingerprint(n)==before
            portable=dict(before,snapshot=[dict(fen=fen,repetitions=reps,mass=mass)
                                           for (fen,reps),mass in sorted(before['snapshot'].items())])
            return dict(rows=rows,snapshots=snapshots,proofs=s.proofs(),removals=s.removals(),state=s.state(),
                        calls=calls,maximumServiceSeconds=maximum,initial=portable,work=work)


def check(record,case,model,odds,head,plan,expectation=True):
    cache={}
    snapshots={int(k):v for k,v in record['snapshots'].items()};proofs=record['proofs'];removals=record['removals']
    audit.audit_proofs(proofs,case,model,odds,head,cache);audit.audit_removals(removals,snapshots,proofs)
    for snapshot in snapshots.values():check_partition(snapshot,case,model,odds,head)
    gold=target(case,model,odds,head);sums=defaultdict(float);weights=[]
    for i,row in enumerate(record['rows']):
        assert row['targetDepth']==len(case['events'])
        key,w=audit.verify(row,snapshots,proofs,removals,case,model,odds,head,cache)
        if w:assert key in gold;sums[key]+=w
        weights.append(w)
    if record['state']['exhausted']:assert not gold
    if not expectation:return dict(paths=len(weights),proofs=len(proofs),removals=len(removals))
    count=plan['trials'];assert len(weights)==count or record['state']['exhausted']
    initial=next(iter(snapshots.values()));upper=math.exp(initial['logEvidence'])*math.fsum(p['mass'] for p in initial['parts'])
    bound=upper*math.sqrt(math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/(2*count))
    mass_error=abs(math.fsum(weights)/count-math.fsum(gold.values()))
    component=max((abs(sums.get(k,0.)/count-v) for k,v in gold.items()),default=0.)
    assert max(mass_error,component)<=bound+1e-14,(mass_error,component,bound)
    return dict(paths=len(weights),proofs=len(proofs),removals=len(removals),massError=mass_error,
                componentError=component,tolerance=bound,truthSupport=len(gold))


def stream(plan,case,model,seed,mode,sliced):
    cut=2 if case['side'] else 1;snapshots={};rows=[];prime=[];boundaries=0
    with fresh(plan,case,model) as n:
        for event in case['events'][:cut]:n.append(**event)
        with Proposal(n,seed,True,plan['cacheBytes']) as s:
            index(s,snapshots)
            for _ in range(plan['primeTrials']):
                row,c,_=draw(s,snapshots,sliced);assert row is not None;prime.append(row);boundaries+=c
            if mode=='partial':
                while not (s.state()['phase']==3 and s.state()['cursor']>=1):
                    assert not s.state()['ready'];s.advance(5.,work=1)
            else:
                ready(s,sliced);assert s.state()['ready']
            for event in case['events'][cut:]:n.append(**event)
            n.advance(5.,work=17,schedule=5)
            old=s.state();s.advance(0.);assert old==s.state()
            if mode=='unread':assert s.take() is None
            before=fingerprint(n)
            for _ in range(plan['streamTrials']):
                row,c,_=draw(s,snapshots,sliced);boundaries+=c
                if row is None:break
                rows.append(row)
            assert fingerprint(n)==before
            state=s.state();assert state['synchronizations']>0
            if mode=='unread':assert state['revokedPublications'] and state['extensions']
            return dict(rows=rows,prime=prime,snapshots=snapshots,proofs=s.proofs(),removals=s.removals(),state=state,
                        mode=mode,boundaries=boundaries,prefix=cut)


def run_case(plan,i,model):
    out=ROOT/plan['output'];case=read(out/'cases.json')[i];odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    seed=plan['sampleSeed']+1000*i+100*model;checks=[];records=[];streams=[]
    with fresh(plan,case,model) as n,fresh(plan,case,model,ROOT/plan['parentLibrary']) as old:
        for event in case['events']:n.append(**event);old.append(**event)
        n.advance(5.,work=17,schedule=5);old.advance(5.,work=17,schedule=5)
        assert fingerprint(n)==fingerprint(old)
        if n.bounds()['upper']>0:
            with Proposal(n,seed,False) as candidate,Persistent(old,seed) as frozen:
                for _ in range(plan['parityTrials']):
                    legacy_ready(candidate,True);legacy_ready(frozen,True);assert candidate.take()==frozen.take()
            checks.append(dict(mode='default-off',trials=plan['parityTrials']))
    for work in (0,17,'complete'):
        a=static(plan,case,model,seed,work,False,plan['cacheBytes'])
        b=static(plan,case,model,seed,work,True,plan['cacheBytes'])
        for key in ('rows','snapshots','proofs','removals','state','initial'):assert a[key]==b[key],(work,key)
        result=check(a,case,model,odds,head,plan);result.update(mode=work,boundaries=b['calls'],maximumAtomicSeconds=b['maximumServiceSeconds'])
        checks.append(result);records.append(a)
    # Capacity is an explicit resource limit; refusing a new proof cannot erase support.
    limited_plan=dict(plan,trials=plan['parityTrials'])
    limited=static(limited_plan,case,model,seed,0,True,0)
    assert not limited['proofs'] and not limited['removals'];check(limited,case,model,odds,head,limited_plan)
    records.append(limited)
    faults=0
    with fresh(plan,case,model) as n:
        for event in case['events']:n.append(**event)
        with Proposal(n,seed,True) as s:
            n.lib.xp_identity_faults.argtypes=[C.c_void_p];n.lib.xp_identity_faults.restype=C.c_int
            assert n.lib.xp_identity_faults(s.ptr)==2
            for op in (lambda:n.add_seed(case['fen'],.5),n.close,lambda:s.advance(-1),lambda:s.advance(float('nan'))):
                try:op()
                except RuntimeError:faults+=1
                else:raise AssertionError('invalid ownership/deadline accepted')
    if case.get('generated'):
        for mode in ('partial','unread'):
            for k in range(plan['streamSeeds']):
                a=stream(plan,case,model,seed+10+k,mode,False);b=stream(plan,case,model,seed+10+k,mode,True)
                for key in ('rows','prime','snapshots','proofs','removals','state'):assert a[key]==b[key],(mode,key)
                check(a,case,model,odds,head,plan,False)
                prefix=dict(case,events=case['events'][:a['prefix']]);allproofs=a['proofs'];removals=a['removals']
                for row in a['prime']:audit.verify(row,a['snapshots'],allproofs,removals,prefix,model,odds,head)
                a['boundaries']=b['boundaries'];streams.append(a)
    corruptions=0
    for rec in records[:3]:
        if rec['proofs']:
            broken=copy.deepcopy(rec['proofs']);broken[0]['required']=broken[0]['depth']
            try:audit.audit_proofs(broken,case,model,odds,head)
            except AssertionError:corruptions+=1
            else:raise AssertionError('invalid proof accepted')
        if rec['rows']:
            broken=copy.deepcopy(rec['rows'][0]);broken['upper']+=1
            try:audit.verify(broken,rec['snapshots'],rec['proofs'],rec['removals'],case,model,odds,head)
            except AssertionError:corruptions+=1
            else:raise AssertionError('invalid proposal mass accepted')
    with gzip.open(out/f'evidence-{i:02}-m{model}.json.gz','xt') as f:json.dump(dict(records=records,streams=streams),f)
    return dict(case=i,model=model,checks=checks,streams=len(streams),faults=faults,corruptions=corruptions,
                proofHits=sum(r['state']['proofHits'] for r in records),sourcePrunes=sum(len(r['removals']) for r in records),
                dependencyProofs=sum(bool(p['children']) for r in records for p in r['proofs']))


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan['remoteHashes']}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{cpu for lane in hw['lanes'] for cpu in lane})
            cmd=['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/proof_sampler_repair/diagnostic.cpp'),'-o',str(out/'proof.so')]
            with (out/'build.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
            save(out/'build.json',dict(command=cmd,binarySha256=sha(out/'proof.so')))
            from benchmarks.proof_sampler_repair.source_contract import run as source_contract
            old=source_contract(plan,ROOT/plan['negativeLibrary'],'negative')
            corrected=source_contract(plan,out/'proof.so','corrected')
            assert not old['passed'] and corrected['passed'],(old,corrected)
            save(out/'source-accounting.json',dict(negative=old,corrected=corrected))
            print('source-accounting contract passed; negative control rejected',flush=True)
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
                for future in futures:receipts.extend(future.result())
            assert len(receipts)==len(tasks)
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.proof_sampler_repair.review import review
            save(out/'review.json',review(path))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


def supervise(path):
    plan=read(path);started=time.monotonic()
    command=[sys.executable,'-B',str(Path(__file__).resolve()),'--plan',str(path),'--supervised']
    child=subprocess.Popen(command,cwd=ROOT,start_new_session=True)
    timed_out=False
    try:code=child.wait(timeout=plan['wallSeconds'])
    except subprocess.TimeoutExpired:
        timed_out=True
        os.killpg(child.pid,signal.SIGTERM)
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:pass
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        child.wait();code=124
    out=ROOT/plan['output']
    if out.is_dir():save(out/'watchdog.json',dict(seconds=time.monotonic()-started,limit=plan['wallSeconds'],timedOut=timed_out,exitCode=code))
    raise SystemExit(code)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--case',type=int);parser.add_argument('--model',type=int);parser.add_argument('--supervised',action='store_true')
    args=parser.parse_args()
    if args.case is None:
        if args.supervised:main(args.plan.resolve())
        else:supervise(args.plan.resolve())
    else:
        plan=read(args.plan);cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        started=time.monotonic();record=run_case(plan,args.case,args.model)
        record.update(elapsed=time.monotonic()-started,affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        save(ROOT/plan['output']/f'result-{args.case:02}-m{args.model}.json',record)
