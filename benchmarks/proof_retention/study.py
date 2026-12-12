"""Compose, qualify, then compare proof sharing on preregistered private histories."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.histories import private_case,write_gz
from benchmarks.persistent_bridge.histories import private_only
from benchmarks.persistent_bridge.control import LiveParent,memory
from benchmarks.proof_sampler.native import Proposal
from benchmarks.carried_histories.native import Bank
from benchmarks.proof_retention.control import update

ARMS=('retained','proof')


def forecast(plan,i,arm):
    out=ROOT/plan['output'];case=read(out/f'private-{i:02}.json');side=case['side']=='white'
    consumed=0;rows=[]
    with LiveParent(out/'bridge.so',FowBoard().fen(),side,1,ROOT/plan['odds'],ROOT/plan['head'],capacity=plan['capacity']) as n:
        assert observation(FowBoard(),side)==case['initialView']
        with Proposal(n,plan['sampleSeed']+i,arm=='proof',plan['cacheBytes']) as sampler,Bank(n,plan['carrySeed']+i) as bank:
            for turn in case['turns']:
                start=time.monotonic();ply=turn['ply'];query=ply>=8 and (ply-int(not side))%8==0
                boards,evidence,row=update(n,sampler,bank,case['events'][consumed:ply],ply,start,turn['seconds'],plan)
                consumed=ply;row.update(ply=ply,query=query)
                if not query:evidence.pop('bank')
                encoded=time.monotonic()
                name=f'evidence-{i:02}-{arm}-{ply:03}.json.gz';row['evidencePath']=name;write_gz(out/name,evidence)
                if query:
                    name=f'projection-{i:02}-{arm}-{ply:03}.json.gz';row['boardsPath']=name;write_gz(out/name,boards)
                row['diagnosticWriteSeconds']=time.monotonic()-encoded
                rows.append(row);del boards,evidence
            began=time.monotonic();proofs=sampler.proofs();removals=sampler.removals()
            write_gz(out/f'proofs-{i:02}-{arm}.json.gz',dict(proofs=proofs,removals=removals))
            export_seconds=time.monotonic()-began
            storage=n.storage();usage=memory()
    write_gz(out/f'forecast-{i:02}-{arm}.json.gz',dict(case=i,arm=arm,rows=rows,
        affinity=sorted(os.sched_getaffinity(0)),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        finalStorage=storage,finalMemory=usage,diagnosticProofExportSeconds=export_seconds))


def parallel(plan,out,hw,tasks,stage):
    stop=threading.Event();workers=len(hw['lanes']);receipts=[]
    def worker(lane,chunk):
        done=[]
        for task in chunk:
            if stop.is_set():break
            i,arm=task
            cmd=['taskset','-c',','.join(map(str,lane)),str(ROOT/plan['python']),'-B',str(Path(__file__).resolve()),
                 '--plan',str(ROOT/plan['protocol']),'--case',str(i),'--stage',stage]
            if arm:cmd.extend(['--arm',arm])
            try:
                with (out/f'{stage}-{i:02}-{arm or "both"}.log').open('x') as log:
                    subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,
                                   timeout=plan['auditCaseSeconds'] if stage=='audit' else plan['caseSeconds'])
            except BaseException:stop.set();raise
            done.append(task);print('closed',stage,i,arm,flush=True)
        return done
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(worker,lane,tasks[i::workers]) for i,lane in enumerate(hw['lanes'])]
        for f in futures:receipts.extend(f.result())
    assert sorted(receipts)==sorted(tasks)


def main(path):
    plan=read(path);out=ROOT/plan['output']
    with compute_slot(plan['id']):
        pins={**plan['hashes'],**plan['remoteHashes']}
        for name,h in pins.items():assert sha(ROOT/name)==h,name
        assert read(ROOT/plan['sourceAudit'])['passed']
        out.mkdir();save(out/'protocol.json',plan)
        try:
            hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
            os.sched_setaffinity(0,{cpu for lane in hw['lanes'] for cpu in lane})
            from benchmarks.proof_retention.build import build
            from benchmarks.proof_retention.qualify import qualify
            build(out);qualify(plan,out);print('composition qualification passed',flush=True)
            for i,spec in enumerate(plan['cases']):
                save(out/f'private-{i:02}.json',private_only(private_case(ROOT/spec['folder'],spec['side'],plan['maxPly'])))
            tasks=[(i,arm) for i in range(len(plan['cases'])) for arm in (ARMS if i%2==0 else ARMS[::-1])]
            parallel(plan,out,hw,tasks,'forecast')
            for name,h in pins.items():assert sha(ROOT/name)==h,name
            save(out/'sealed.json',{p.name:sha(p) for p in out.iterdir() if p.is_file()})
            parallel(plan,out,hw,[(i,'') for i in range(len(plan['cases']))],'audit')
            save(out/'audit-sealed.json',{p.name:sha(p) for p in out.glob('audit-case-*.json')})
            from benchmarks.proof_retention.review import review
            save(out/'review.json',review(plan,out))
        except BaseException as e:save(out/'failure.json',dict(error=repr(e)));raise


def supervise(path):
    plan=read(path);started=time.monotonic();child=subprocess.Popen(
        [sys.executable,'-B',str(Path(__file__).resolve()),'--plan',str(path),'--supervised'],cwd=ROOT,start_new_session=True)
    timed_out=False
    try:code=child.wait(timeout=plan['wallSeconds'])
    except subprocess.TimeoutExpired:
        timed_out=True;os.killpg(child.pid,signal.SIGTERM)
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:pass
        try:os.killpg(child.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        child.wait();code=124
    out=ROOT/plan['output']
    if out.is_dir():save(out/'watchdog.json',dict(seconds=time.monotonic()-started,limit=plan['wallSeconds'],timedOut=timed_out,exitCode=code))
    raise SystemExit(code)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--case',type=int);parser.add_argument('--arm',choices=ARMS)
    parser.add_argument('--stage',choices=('forecast','audit'));parser.add_argument('--supervised',action='store_true')
    a=parser.parse_args()
    if a.case is None:
        if a.supervised:main(a.plan.resolve())
        else:supervise(a.plan.resolve())
    else:
        plan=read(a.plan);cap=plan['resources']['rssGateGiB']*1024**3;resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        if a.stage=='forecast':forecast(plan,a.case,a.arm)
        else:
            from benchmarks.proof_retention.review import audit_case
            audit_case(plan,a.case)
