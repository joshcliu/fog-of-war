"""Build/checkpoint qualification under one source/compute owner; no games."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.private_checkpoint import build
from scripts.learning.process_tree import process_tree

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(v,f,indent=2,allow_nan=False);f.write('\n')

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=read(a.plan);assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins=dict(plan['hashes']);pins.update(plan['remoteHashes']);payload=ROOT/plan['payload']
        for name,spec in read(payload/'package-manifest.json')['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve())]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        started=time.monotonic();attempts=[];guard=threading.Lock();stop=threading.Event();built={};failed=True
        def progress(status):
            tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(status=status,attempts=attempts,
                seconds=time.monotonic()-started,checkedAt=datetime.now(timezone.utc).isoformat())))
            tmp.replace(out/'progress.json')
        def run(label,command,lane=0,timeout=600):
            folder=out/label;folder.mkdir(exist_ok=False);began=time.monotonic();peak=0;reason=None
            cmd=['taskset','-c',','.join(map(str,lanes[lane])),*map(str,command)]
            env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
                CUDA_VISIBLE_DEVICES='',PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE='1')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,pass_fds=(fd,),start_new_session=True)
                try:
                    while child.poll() is None:
                        rss,_=process_tree(child.pid);peak=max(peak,rss)
                        if peak>plan['resources']['workerRssGiB']*1024**3:raise MemoryError('Worker RSS limit')
                        if time.monotonic()-began>timeout:raise TimeoutError('Worker wall limit')
                        time.sleep(.25)
                except BaseException as exc:
                    reason=repr(exc)
                    import signal
                    _,owned=process_tree(child.pid);groups={child.pid}
                    for pid in owned:
                        try:groups.add(os.getpgid(pid))
                        except ProcessLookupError:pass
                    groups.discard(os.getpgrp())
                    for group in groups:
                        try:os.killpg(group,signal.SIGKILL)
                        except ProcessLookupError:pass
                code=child.wait()
            row=dict(label=label,command=cmd,cpus=lanes[lane],pid=child.pid,returncode=code,
                reason=reason,seconds=time.monotonic()-began,peakRssBytes=peak,ok=code==0 and reason is None)
            save(folder/'execution.json',row)
            with guard:attempts.append(row);progress(label)
            if not row['ok']:stop.set()
            assert row['ok'],label+' failed'
            return read(folder/'result.json') if (folder/'result.json').exists() else row
        try:
            built.update(build.prepare(plan));progress('building separate parent and checkpoint library')
            for arm in ('parent','candidate'):
                folder=ROOT/plan['build']/arm
                run('build-'+arm,['env','CARGO_BUILD_JOBS=4','CARGO_TARGET_DIR='+str(folder/'cargo-target'),
                    'CARGO_HOME='+str(ROOT/plan['rustBase']/'cargo'),'RUSTUP_HOME='+str(ROOT/plan['rustBase']/'rustup'),
                    'PATH='+str(ROOT/plan['rustBase']/'cargo/bin')+os.pathsep+os.environ['PATH'],
                    python.parent/'maturin','build','--release','--locked','--offline','--manifest-path',
                    folder/'source/fow_rust/Cargo.toml','--interpreter',python,'--out',folder/'wheels'])
                build.unpack(folder);built.update({str(p.relative_to(ROOT)):sha(p) for p in (folder/'native').rglob('*') if p.is_file()})
            save(out/'build-manifest.json',dict(hashes=built,protocolSha256=sha(a.plan)))
            def probe(label,arm,stage,index=None,lane=0):
                cmd=[python,'-B',ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                    python,'-B',ROOT/'benchmarks/private_checkpoint/probe.py','--plan',a.plan.resolve(),
                    '--output',out/label,'--arm',arm,'--stage',stage]
                if index is not None:cmd+=['--index',str(index)]
                return run(label,cmd,lane,plan['caseSeconds'])
            prints=[probe('fingerprint-'+arm,arm,'fingerprint') for arm in ('frozen','parent','off')]
            assert prints[0]==prints[1]==prints[2],'Frozen/default-off fingerprint mismatch'
            assert probe('contracts','checkpoint','contracts')['passed']
            slots=out/'startup-slots';slots.mkdir()
            for i in range(2):(slots/str(i)).touch(exist_ok=False)
            def lane_work(lane):
                rows=[]
                for i in range(lane,len(plan['cases']),len(lanes)):
                    if stop.is_set():break
                    arms=('parent','off','checkpoint') if i%2==0 else ('checkpoint','off','parent')
                    results={arm:probe(f'case-{i:02d}-{arm}',arm,'private',i,lane) for arm in arms}
                    assert len({r['available'] for r in results.values()})==1,'Private reconstruction availability changed'
                    available=results['parent']['available']
                    if available:assert results['parent']['fixed']==results['off']['fixed']==results['checkpoint']['fixed'],'Checkpoint changed fixed-work decision'
                    assert results['checkpoint']['pending']['passed']
                    rows.append(dict(index=i,available=available,parity=True,
                        quanta=results['checkpoint']['pending']['continuedQuanta'],
                        targetRecorded=results['checkpoint'].get('policyTargetRecorded',False)))
                return rows
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:
                rows=[row for block in pool.map(lane_work,range(len(lanes))) for row in block]
            assert len(rows)==len(plan['cases']) and sum(r['available'] for r in rows)>=4
            save(out/'gate.json',dict(passed=True,cases=rows,beliefCheckpointQualified=True,
                fullControllerCheckpoint=False,automaticGames=False,automaticTraining=False,strengthEvidence=False))
            failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after)
            build_after={p:sha(ROOT/p) for p in built};save(out/'build-after.json',build_after)
            clean=after==pins and build_after==built;failed|=not clean
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=clean,
                seconds=time.monotonic()-started,completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))
            assert clean

if __name__=='__main__':main()
