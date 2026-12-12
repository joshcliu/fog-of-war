"""Build and qualify the weighted belief component; no playing-bot changes."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import gzip
import math
import os
from pathlib import Path
import random
import subprocess
import resource
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.native import Native
from benchmarks.weighted_belief import reference as ref


def generated(seed,plies=6):
    rng=random.Random(seed);board=FowBoard();counts=Counter({position_key(board):1});records=[]
    for _ in range(plies):
        choices=[]
        for move in sorted(fow_moves(board),key=lambda m:m.uci()):
            board.push(move);key=position_key(board);counts[key]+=1
            if outcome(board,counts) is None:choices.append(move)
            counts[key]-=1;board.pop()
        if not choices:break
        move=rng.choice(choices);side=board.turn;board.push(move);counts[position_key(board)]+=1
        records.append(dict(ownSide=side,action=move.uci(),white=observation(board,True),black=observation(board,False)))
    assert len(records)==plies,('short generated fixture',seed)
    return records


def events(records,side):
    return [dict(view=r['white' if side else 'black'],own=r['action'] if r['ownSide']==side else '',continued=True) for r in records]


def special(fen,moves,side):
    board=FowBoard(fen);out=[]
    for action in moves:
        assert action in {m.uci() for m in fow_moves(board)}
        own=board.turn==side;board.push_uci(action)
        out.append(dict(view=observation(board,side),own=action if own else '',continued=True))
    return out


def run_case(plan,lib,case,model):
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    table=ref.initial(case['fen'],case.get('repetitions',''));gold=[]
    for event in case['events']:
        table=ref.step(table,event,case['side'],model,odds,head);gold.append(table)
    result=[]
    for mode in ('breadth','deep','mixed','stream','compact','late'):
        schedule={'breadth':0,'deep':1}.get(mode,2)
        with Native(lib,case['fen'],case['side'],model,ROOT/plan['odds'],ROOT/plan['head'],
                    repetitions=case.get('repetitions',''),mass=.25 if mode=='late' else 1.,capacity=plan['capacity']) as n:
            if mode=='late':
                for event in case['events']:n.append(**event)
                n.advance(1.,3,schedule)
                n.add_seed(case['fen'],.75,case.get('repetitions',''))
            elif mode in ('breadth','deep','mixed'):
                for event in case['events']:n.append(**event)
            else:
                for i,event in enumerate(case['events']):
                    n.append(**event)
                    assert n.stats()['current']==0
                    if mode=='stream':n.advance(1.,1,schedule)
                    else:
                        while n.pending():n.advance(2.,4096,schedule)
                        # Compaction preserves relative probabilities while discarding old processed structure.
                        target=gold[i];total=sum(target.values())
                        current=n.snapshot();got=sum(current.values())
                        ref.compare({k:v/got for k,v in current.items()} if got else {},
                                    {k:v/total for k,v in target.items()} if total else {})
                        n.compact()
            zero_before=n.stats();n.advance(0.,1,schedule);assert n.stats()==zero_before
            pauses=0
            while n.pending():
                n.advance(2.,1 if mode=='mixed' else 4096,schedule);pauses+=1
                if pauses>plan['maxServices']:raise RuntimeError('qualification service bound')
            actual=n.snapshot();target=gold[-1]
            if mode=='compact':
                a,b=sum(actual.values()),sum(target.values())
                if b:assert abs(n.stats()['logEvidence']-math.log(b))<1e-10
                actual={k:v/a for k,v in actual.items()} if a else {}
                target={k:v/b for k,v in target.items()} if b else {}
            receipt=ref.compare(actual,target)
            evidence=ROOT/plan['output']/f"evidence-{case['id']}-model{model}-{mode}.json.gz"
            with gzip.open(evidence,'xt') as handle:
                json.dump(dict(rows=[[fen,reps,mass] for (fen,reps),mass in sorted(actual.items())],
                               stats=n.stats()),handle)
            result.append(dict(mode=mode,model=model,**receipt,stats=n.stats(),pauses=pauses))
    return dict(id=case['id'],checks=result)


def main(path):
    plan=read(path)
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan.get('remoteHashes',{})}
        for name,digest in pins.items():assert sha(ROOT/name)==digest,name
        out=ROOT/plan['output'];out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],4);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
            lib=out/'weighted-belief.so'
            command=['c++','-std=c++17','-O3','-shared','-fPIC',str(ROOT/'benchmarks/weighted_belief/kernel.cpp'),'-o',str(lib)]
            with (out/'build.log').open('x') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=180,check=True)
            save(out/'build.json',dict(command=command,binarySha256=sha(lib),compiler=subprocess.check_output(['c++','--version'],text=True)))
            cases=[]
            for seed in plan['seeds']:
                records=generated(seed,plan['plies'])
                for side in (True,False):cases.append(dict(id=f'{seed}-{side}',fen=FowBoard().fen(),side=side,events=events(records,side)))
            for spec in plan['special']:
                spec=dict(spec)
                if spec.get('warmup'):
                    board=FowBoard(spec['fen']);reps={ref.canonical(board,False):1}
                    for action in spec['warmup']:
                        board.push_uci(action);key=ref.canonical(board,False);reps[key]=reps.get(key,0)+1
                    spec['fen']=ref.canonical(board);spec['repetitions']=ref.encode(reps)
                cases.append(dict(**spec,events=special(spec['fen'],spec['moves'],spec['side'])))
            save(out/'cases.json',cases)
            receipts=[]
            tasks=[(i,model) for i in range(len(cases)) for model in (0,1)]
            stopped=threading.Event()
            def lane_worker(lane,tasks):
                rows=[]
                for i,model in tasks:
                    if stopped.is_set():break
                    dest=out/f"case-{cases[i]['id']}-model{model}.json"
                    command=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',
                             str(Path(__file__).resolve()),'--plan',str(path),'--case',str(i),'--model',str(model)]
                    try:
                        with dest.with_suffix('.log').open('x') as log:
                            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=plan['caseSeconds'],check=True)
                    except BaseException:
                        stopped.set();raise
                    receipt=read(dest);rows.append(receipt)
                    print(cases[i]['id'],model,'passed',round(receipt['elapsed'],3),flush=True)
                return rows
            workers=len(hw['lanes'])
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures=[pool.submit(lane_worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
                for future in futures:receipts.extend(future.result())
            # Explicit resource failure: no silent pruning or ordinary completion.
            with Native(lib,FowBoard().fen(),True,capacity=1) as n:
                board=FowBoard();board.push_uci('e2e4');n.append(observation(board,True),'e2e4')
                try:n.advance(1.,100)
                except RuntimeError as e:assert 'capacity exhausted' in str(e)
                else:raise AssertionError('missing capacity refusal')
                try:n.advance(1.,100)
                except RuntimeError:pass
                else:raise AssertionError('resumed poisoned capacity state')
            for name,digest in pins.items():assert sha(ROOT/name)==digest,name
            assert len(receipts)==len(tasks)
            assert any(c['stats']['merges']>0 for r in receipts for c in r['checks'] if c['mode']!='late')
            save(out/'artifacts.json',{str(p.relative_to(out)):sha(p) for p in out.iterdir() if p.is_file()})
            from benchmarks.weighted_belief.review import review
            independent=review(path)
            save(out/'independent-review.json',independent)
            save(out/'review.json',dict(passed=True,cases=len(cases),checks=sum(len(r['checks']) for r in receipts),
                models=[0,1],schedules=6,capacityRefusal=True,binarySha256=sha(lib),receipts=receipts,
                strengthEvidence=False,limitations='Mechanics only on generated and explicit rule fixtures. No main-bot integration or model quality/playing-strength qualification.'))
        except BaseException as e:
            save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--case',type=int);parser.add_argument('--model',type=int,choices=(0,1))
    args=parser.parse_args();path=args.plan.resolve()
    if args.case is None:main(path)
    else:
        plan=read(path);out=ROOT/plan['output'];case=read(out/'cases.json')[args.case]
        cap=plan['resources']['rssGateGiB']*1024**3
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        started=time.monotonic();receipt=run_case(plan,out/'weighted-belief.so',case,args.model)
        receipt['elapsed']=time.monotonic()-started
        receipt['affinity']=sorted(os.sched_getaffinity(0))
        receipt['peakRssKiB']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        save(out/f"case-{case['id']}-model{args.model}.json",receipt)
