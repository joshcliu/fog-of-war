"""Fresh-state continuation qualification, never a playing strength test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.private_checkpoint.study import read,save,sha
from scripts.learning.process_tree import process_tree

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);a=ap.parse_args();plan=read(a.plan)
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']};payload=ROOT/plan['payload']
        for name,spec in read(payload/'package-manifest.json')['files'].items():pins[str((payload/name).relative_to(ROOT))]=spec['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve())]=sha(python)
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins;return actual
        save(out/'inputs-before.json',verify());hw=hardware(plan['resources'],len(plan['cases']));save(out/'hardware.json',hw)
        lanes=hw['lanes'];os.sched_setaffinity(0,{c for lane in lanes for c in lane})
        slots=out/'startup-slots';slots.mkdir()
        for i in range(2):(slots/str(i)).touch(exist_ok=False)
        start=time.monotonic();attempts=[];guard=threading.Lock();failed=True
        def progress(status):
            tmp=out/'progress.tmp';tmp.write_text(json.dumps(dict(status=status,attempts=attempts,
                seconds=time.monotonic()-start,checkedAt=datetime.now(timezone.utc).isoformat())));tmp.replace(out/'progress.json')
        def work(i):
            folder=out/f'case-{i:02d}';folder.mkdir(exist_ok=False);began=time.monotonic();peak=0;error=None
            lane=lanes[i%len(lanes)]
            cmd=['taskset','-c',','.join(map(str,lane)),str(python),'-B',str(ROOT/'benchmarks/misty_thp/launch.py'),'--mode','off','--',
                str(python),'-B',str(ROOT/'benchmarks/controller_checkpoint/worker_v2.py'),'--plan',str(a.plan.resolve()),'--output',str(folder),'--index',str(i)]
            env=dict(os.environ,PYTHONPATH=str(ROOT),PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
            with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=stdout,stderr=stderr,env=env,pass_fds=(fd,),start_new_session=True)
                try:
                    while child.poll() is None:
                        rss,_=process_tree(child.pid);peak=max(peak,rss)
                        if peak>plan['resources']['workerRssGiB']*1024**3:raise MemoryError('Case RSS exceeded')
                        if time.monotonic()-began>plan['caseSeconds']:raise TimeoutError('Case wall exceeded')
                        time.sleep(.25)
                except BaseException as exc:
                    error=repr(exc)
                    _,owned=process_tree(child.pid);groups={child.pid}
                    for pid in owned:
                        try:groups.add(os.getpgid(pid))
                        except ProcessLookupError:pass
                    groups.discard(os.getpgrp())
                    for group in groups:
                        try:os.killpg(group,signal.SIGKILL)
                        except ProcessLookupError:pass
                code=child.wait()
            row=dict(index=i,command=cmd,pid=child.pid,cpus=lane,returncode=code,error=error,
                seconds=time.monotonic()-began,peakRssBytes=peak,passed=code==0 and error is None)
            save(folder/'execution.json',row)
            with guard:attempts.append(row);progress('qualification')
            return row
        try:
            assert len(lanes)==len(plan['cases']),'This protocol requires six disjoint lanes'
            progress('qualification')
            with ThreadPoolExecutor(max_workers=len(lanes)) as pool:rows=list(pool.map(work,range(len(plan['cases']))))
            assert all(r['passed'] for r in rows),'At least one case failed; no rerolls'
            cases=[read(out/f'case-{i:02d}/result.json') for i in range(len(rows))]
            useful=sum(any(s.get('policyParity') for s in c['steps']) for c in cases)
            followups=sum(s.get('policyParity',False) for c in cases for s in c['steps'])
            assert useful>=4 and followups>=6,'Insufficient nonterminal available followups'
            save(out/'gate.json',dict(passed=True,cases=cases,usefulCases=useful,matchedFollowups=followups,
                limitedToCompletedSingleThreadQueries=True,automaticTraining=False,automaticGames=False,strengthEvidence=False))
            failed=False
        except BaseException as exc:save(out/'failure.json',dict(error=repr(exc)));raise
        finally:
            after={p:sha(ROOT/p) for p in pins};save(out/'inputs-after.json',after);clean=after==pins;failed|=not clean
            progress('failed' if failed else 'completed')
            save(out/'terminal.json',dict(failed=failed,provenancePassed=clean,seconds=time.monotonic()-start,
                completedAt=datetime.now(timezone.utc).isoformat(),defaultChanged=False))
            assert clean

if __name__=='__main__':main()
