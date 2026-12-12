"""Qualify resumable samples across parent updates and private observations."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import ctypes as C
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

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.weighted_belief.study import generated, events, special
from benchmarks.weighted_belief import reference as ref
from benchmarks.frontier_bridge.native import Bridge
from benchmarks.frontier_bridge.study import fingerprint, next_trial
from benchmarks.persistent_bridge.native import Parent, Persistent
from benchmarks.persistent_bridge.reference import target, check_partition, verify


def index(s):
    while s.state()['phase'] == 0: s.advance(5., work=1)
    assert s.state()['phase'] == 1
    return dict(parts=s.partition(), endpoint=s.owner.stats()['events'],
                logEvidence=s.owner.stats()['logEvidence'])


def ready(s, sliced):
    boundaries = 0
    while not s.state()['ready']:
        before = s.state(); s.advance(0.); assert s.state() == before
        s.advance(5., work=1 if sliced else None); boundaries += 1
    return boundaries


def settle(n):
    while n.pending(): n.advance(5., schedule=5)
    if n.bounds()['current'] > 0: n.compact()


def fresh(plan, case, model, library=None):
    return Parent(library or ROOT/plan['output']/'bridge.so', case['fen'], case['side'], model,
                  ROOT/plan['odds'], ROOT/plan['head'], repetitions=case.get('repetitions',''),
                  capacity=plan['capacity'])


def stream(plan, case, model, seed, mode, sliced):
    cut = 2 if case['side'] else 1
    with fresh(plan, case, model) as n:
        for event in case['events'][:cut]: n.append(**event)
        if mode == 'unread': settle(n)
        with Persistent(n, seed) as s:
            if mode == 'index':
                s.advance(5., work=1); assert s.state()['phase'] == 0
                for event in case['events'][cut:]: n.append(**event)
                settle(n)
                old=s.state();s.advance(0.);assert old==s.state()
                # A positive service synchronizes and restarts the derived index.
                s.advance(5., work=1); snapshot=index(s)
            else:
                snapshot=index(s);s.advance(5., work=1)
                if mode == 'partial':
                    while not (s.state()['phase'] == 3 and s.state()['cursor'] >= 1):
                        assert not s.state()['ready'];s.advance(5., work=1)
                    n.advance(5., work=17, schedule=5)
                elif mode == 'unread':
                    ready(s, sliced); old=s.state();s.advance(.001)
                    assert s.state()==old, 'unacknowledged result overwritten'
                for event in case['events'][cut:]: n.append(**event)
                settle(n)
                before=s.state();s.advance(0.);assert before==s.state()
                if mode == 'unread': assert s.take() is None, 'stale publication escaped'
            before=fingerprint(n); boundaries=ready(s,sliced);row=s.take();assert row is not None
            assert fingerprint(n)==before, 'completion mutated the parent'
            state=s.state()
            assert state['synchronizations']>0 and state['indexRebuilds']>0
            if mode=='unread':assert state['revokedPublications']>0 and state['extensions']>0
            return dict(row=row,source=snapshot,mode=mode,state=state,boundaries=boundaries,
                        parentStats=before['stats'])


def run_case(plan, i, model):
    out=ROOT/plan['output'];case=read(out/'cases.json')[i]
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    gold=target(case,model,odds,head); cache={}; checks=[]
    seed=plan['sampleSeed']+100*i+10*model
    # Same frozen parent, old API, and old RNG stream remain exactly compatible.
    with fresh(plan,case,model) as n, fresh(plan,case,model,ROOT/plan['parentLibrary']) as old:
        for event in case['events']:n.append(**event);old.append(**event)
        n.advance(5.,work=17,schedule=5);old.advance(5.,work=17,schedule=5)
        assert fingerprint(n)==fingerprint(old)
        if n.bounds()['upper']>0:
            with Bridge(old,seed) as baseline, Bridge(n,seed) as disabled, Persistent(n,seed) as candidate:
                snapshot=index(candidate);check_partition(snapshot,case,model,odds,head)
                for j in range(plan['parityTrials']):
                    a,_=next_trial(baseline);b,_=next_trial(disabled);ready(candidate,True);c=candidate.take()
                    assert a==b and a=={k:c[k] for k in a}
                    verify(c,snapshot,case,model,odds,head,cache)
                checks.append(dict(mode='parity',trials=plan['parityTrials'],passed=True))
    # Repeated samples after a normalization use the same full-history scale.
    with fresh(plan,case,model) as n:
        for event in case['events']:n.append(**event)
        settle(n)
        if not gold:
            with Persistent(n,seed) as s:
                try:s.advance(5.)
                except RuntimeError as e:assert 'no remaining mass' in str(e)
                else:raise AssertionError('contradictory complete frontier accepted')
            checks.append(dict(mode='complete',empty=True))
        else:
            with Persistent(n,seed) as s:
                snapshot=index(s);check_partition(snapshot,case,model,odds,head)
                sums=defaultdict(float);weights=[];before=fingerprint(n)
                for name in ('ps_model_mutation','ps_history_mutation'):
                    f=getattr(n.lib,name);f.argtypes=[C.c_void_p];f.restype=C.c_int;assert f(s.ptr)==1
                for operation in (lambda:n.add_seed(case['fen'],.5),n.close):
                    try:operation()
                    except RuntimeError:pass
                    else:raise AssertionError('unsafe parent ownership mutation permitted')
                dest=out/f'samples-{i:02}-m{model}.jsonl.gz'
                with gzip.open(dest,'xt') as handle:
                    for j in range(plan['trials']):
                        ready(s,False);row=s.take();key,w=verify(row,snapshot,case,model,odds,head,cache)
                        assert row['trial']==j
                        if w:sums[key]+=w
                        weights.append(w);handle.write(json.dumps(row)+'\n')
                assert fingerprint(n)==before
                upper=math.exp(snapshot['logEvidence'])*math.fsum(p['mass'] for p in snapshot['parts'])
                tolerance=upper*math.sqrt(math.log(2*(len(gold)+1)/plan['perCaseAlpha'])/(2*len(weights)))
                error=abs(math.fsum(weights)/len(weights)-math.fsum(gold.values()))
                component=max((abs(sums.get(k,0.)/len(weights)-v) for k,v in gold.items()),default=0.)
                assert max(error,component)<=tolerance and sums.keys()<=gold.keys()
                checks.append(dict(mode='complete',empty=False,source=snapshot,trials=len(weights),
                                   distinct=len(sums),massError=error,componentError=component,tolerance=tolerance))
    streams=[]
    if case.get('generated'):
        for mode in ('index','partial','unread'):
            for k in range(plan['streamTrials']):
                a=stream(plan,case,model,seed+k,mode,False)
                b=stream(plan,case,model,seed+k,mode,True)
                assert a['row']==b['row'] and a['source']==b['source'] and a['state']==b['state']
                check_partition(a['source'],case,model,odds,head)
                verify(a['row'],a['source'],case,model,odds,head,cache)
                a['sliceBoundaries']=b['boundaries'];streams.append(a)
    save(out/f'streams-{i:02}-m{model}.json',streams)
    return dict(case=i,model=model,checks=checks,streams=len(streams))


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan.get('remoteHashes',{})}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            cmd=['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/persistent_bridge/diagnostic.cpp'),'-o',str(out/'bridge.so')]
            with (out/'build.log').open('x') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
            save(out/'build.json',dict(command=cmd,binarySha256=sha(out/'bridge.so')))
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
            from benchmarks.persistent_bridge.review import review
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
