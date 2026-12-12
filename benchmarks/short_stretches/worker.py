"""Versioned learning dispatcher; keeps historical CPU/GPU-pilot launchers frozen.

CUDA maps large virtual address regions. This opt-in profile uses an aggregate
RSS/wall watchdog; the study owns the compute lock, GPU selection and per-worker
limits. It does not alter system settings or other users' processes.
"""
import argparse
import ctypes
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
# Use exact repository files: an unrelated installed `scripts` package may
# shadow our namespace directory when the launcher starts outside this repo.
import importlib.util

def load_file(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

legacy=load_file('_fogitos_legacy_worker_v2',ROOT/'scripts/remote_worker.py')
save,now=legacy.save,legacy.now
process_tree=load_file('_fogitos_process_tree_v2',ROOT/'scripts/learning/process_tree.py').process_tree
from benchmarks.belief_value.data import sha


def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['launch','worker']);p.add_argument('id')
    p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    assert a.id and all(c.isalnum() or c in '-_' for c in a.id)
    assert a.plan.resolve().is_relative_to(ROOT/'benchmarks/plans')
    plan=json.loads(a.plan.read_text())
    assert plan['id']==a.id and plan['status']=='registered' and plan['resourceProfile']=='learning-rss-v1'
    assert plan['runner'] in ('benchmarks/short_stretches/fit.py','benchmarks/short_stretches/games.py')
    folder=ROOT/'results/remote-jobs'/a.id
    if a.action=='launch':
        folder.mkdir(exist_ok=False)
        save(folder/'request.json',dict(id=a.id,plan=str(a.plan),planSha256=sha(a.plan),submittedAt=now(),
                                       resourceProfile=plan['resourceProfile'],managedLock=True))
        with (folder/'run.log').open('ab') as log:
            child=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'worker',a.id,'--plan',str(a.plan.resolve())],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,close_fds=True)
        print(json.dumps(dict(id=a.id,pid=child.pid,log=str(folder/'run.log'))));return
    state=dict(id=a.id,pid=os.getpid(),command=[str(ROOT/plan['python']),'-B','-u',plan['runner'],'--plan',str(a.plan)],
        status='queued',startedAt=now(),host=os.uname().nodename,managedLock=True,resourceProfile=plan['resourceProfile'],
        addressSpaceLimitGiB=None,aggregateRssWatchdogGiB=128,hardWallSeconds=min(14400,int(plan['wallSeconds'])))
    save(folder/'state.json',state);child=None;peak=0;began=time.monotonic();source_guard=None
    try:
        assert sha(a.plan)==json.loads((folder/'request.json').read_text())['planSha256']
        assert ctypes.CDLL(None,use_errno=True).prctl(36,1,0,0,0)==0
        # A separate source lock remains mandatory even with GPU/CPU workers.
        with (ROOT/'results/.source-slot.lock').open('a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            # Retain ownership through descendant cleanup even on an exception.
            source_guard=os.dup(lock.fileno())
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
                     CUDA_VISIBLE_DEVICES=','.join(str(g) for g in plan['gpus']),PYTHONPATH=str(ROOT),CUBLAS_WORKSPACE_CONFIG=':4096:8')
            child=subprocess.Popen(state['command'],cwd=ROOT,env=env,pass_fds=(lock.fileno(),),start_new_session=True)
            state.update(status='running',checkedAt=now());save(folder/'state.json',state)
            while child.poll() is None:
                rss,_=process_tree(os.getpid());peak=max(peak,rss)
                if peak>128*1024**3:raise RuntimeError('Learning profile aggregate RSS exceeded128GiB')
                if time.monotonic()-began>state['hardWallSeconds']:raise TimeoutError('Learning profile reached4hour wall limit')
                time.sleep(1)
            state.update(status='completed' if child.returncode==0 else 'failed',exitCode=child.returncode,completedAt=now())
    except BaseException as error:
        state.update(status='failed',error=repr(error),completedAt=now());raise
    finally:
        if child is not None:
            _,owned=process_tree(os.getpid());groups={child.pid}
            for pid in owned:
                try:groups.add(os.getpgid(pid))
                except ProcessLookupError:pass
            groups.discard(os.getpgrp())
            for sig in (signal.SIGTERM,signal.SIGKILL):
                for group in groups:
                    try:os.killpg(group,sig)
                    except ProcessLookupError:pass
                if sig==signal.SIGTERM:
                    try:child.wait(timeout=5)
                    except subprocess.TimeoutExpired:pass
            child.wait()
        if source_guard is not None:os.close(source_guard)
        save(folder/'resources.json',dict(peakAggregateRssBytes=peak,seconds=time.monotonic()-began))
        save(folder/'state.json',state)


if __name__=='__main__':main()
