"""Frozen inference component, fresh real-history retained/rebuilt comparison."""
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
from benchmarks.persistent_bridge.histories import private_only,preflight as base_preflight
from benchmarks.persistent_bridge.native import Persistent
from benchmarks.persistent_bridge.control import LiveParent,memory
from benchmarks.carried_histories.native import Bank,project
from benchmarks.carried_histories.history_control import update


def preflight(plan,out):
    from benchmarks.weighted_belief.study import generated,events
    from benchmarks.carried_histories import reference as ref
    from benchmarks.persistent_bridge.study import ready
    base=base_preflight(plan,out);checks=[]
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    for seed in plan['controllerSeeds']:
        game=generated(seed,4)
        for side in (True,False):
            ledger=events(game[:4 if side else 3],side);prefix=2 if side else 1
            case=dict(side=side,events=ledger)
            with LiveParent(out/'bridge.so',FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head']) as n:
                for event in ledger[:prefix]:n.append(**event)
                while n.pending():n.advance(.05,schedule=5)
                n.compact()
                with Persistent(n,seed) as sampler, Bank(n,seed+100) as bank:
                    table={}
                    for i in range(32):
                        ready(sampler,True);row=sampler.take();assert bank.add(row)
                        if row['globalLogWeight'] is not None:
                            table[i]=dict(id=i,fen=row['fen'],repetitions=row['repetitions'],depth=row['depth'],globalLogWeight=row['globalLogWeight'])
                    boards,evidence,row=update(n,sampler,bank,ledger[prefix:],len(ledger),time.monotonic(),.5,plan)
                    for record in evidence['carried']:
                        ref.check(record,case,1,odds,head);ref.apply_record(table,record)
                    for record in evidence['fresh']:
                        if record['globalLogWeight'] is not None:
                            table[record['bankId']]=dict(id=record['bankId'],**{k:record[k] for k in ('fen','repetitions','depth','globalLogWeight')})
                    ref.compare(table,evidence['bank'])
                    cloud=project(evidence['bank'],len(ledger),row['afterBank']['trials'])
                    assert row['carried']>0 and row['afterBank']['pending']==0 and cloud['complete']
                    assert row['seconds']<=.75 and row['source']=='exact'
                    checks.append(dict(seed=seed,side=side,carried=row['carried'],seconds=row['seconds'],passed=True))
    return dict(passed=True,base=base,controller=checks)


def forecast(plan,i,arm):
    out=ROOT/plan['output'];case=read(out/f'private-{i:02}.json');side=case['side']=='white'
    cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
    consumed=0;rows=[]
    with LiveParent(out/'bridge.so',FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
        assert observation(FowBoard(),side)==case['initialView']
        with Persistent(n,plan['sampleSeed']+i) as sampler:
            bank=Bank(n,plan['carrySeed']+i) if arm=='retained' else None
            try:
                for turn in case['turns']:
                    start=time.monotonic();ply=turn['ply'];query=ply>=8 and (ply-int(not side))%8==0
                    boards,evidence,row=update(n,sampler,bank,case['events'][consumed:ply],ply,start,turn['seconds'],plan)
                    consumed=ply;row.update(ply=ply,query=query)
                    # Every carried lineage delta is retained. Encoding/I/O alone
                    # is off-clock; building the records and every readout is charged.
                    if not query:evidence.pop('bank')
                    name=f'evidence-{i:02}-{arm}-{ply:03}.json.gz';row['evidencePath']=name;write_gz(out/name,evidence)
                    if query:
                        name=f'projection-{i:02}-{arm}-{ply:03}.json.gz';row['boardsPath']=name;write_gz(out/name,boards)
                    rows.append(row);del boards,evidence
                storage=n.storage();usage=memory()
            finally:
                if bank:bank.close()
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
            tasks=[(i,arm) for i in range(len(plan['cases'])) for arm in (('rebuilt','retained') if i%2==0 else ('retained','rebuilt'))]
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
            from benchmarks.carried_histories.history_review import review
            save(out/'review.json',review(path))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--case',type=int);p.add_argument('--arm',choices=('rebuilt','retained'))
    a=p.parse_args()
    if a.case is None:main(a.plan.resolve())
    else:forecast(read(a.plan),a.case,a.arm)
