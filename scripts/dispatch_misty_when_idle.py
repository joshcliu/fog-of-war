"""One-shot authorized dispatch. Wait for existing work; never changes automations.

Uses only the existing SSH control socket. Stops on lost auth, changed inputs,
unknown predecessor status, duplicate job or upload failure. No retries/rerolls.
"""
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/'benchmarks/plans/sketch5-misty-incumbent-2026-10-29.json'
OUT=ROOT/'results/misty-dispatch-2026-10-29'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    plan=json.loads(PLAN.read_text())
    inputs={**plan['expectedFilesSha256'],str(PLAN.relative_to(ROOT)):
            hashlib.sha256(PLAN.read_bytes()).hexdigest()}
    state=dict(status='waiting for server',pid=os.getpid(),job=plan['id'],
               startedAt=datetime.now(timezone.utc).isoformat(),inputs=inputs)
    def save(**kwargs):
        state.update(kwargs,checkedAt=datetime.now(timezone.utc).isoformat())
        temp=OUT/'state.tmp';temp.write_text(json.dumps(state,indent=2)+'\n');temp.replace(OUT/'state.json')
    def remote(*args,timeout=90):
        p=subprocess.run([sys.executable,str(ROOT/'scripts/remote_compute.py'),*args],
                         cwd=ROOT,text=True,capture_output=True,timeout=timeout)
        if p.returncode:
            raise RuntimeError(f'remote {args[0]} failed: '+p.stderr[-3000:]+p.stdout[-1000:])
        return p.stdout
    with (OUT/'dispatch.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (OUT/'state.json').exists():
            raise FileExistsError('Existing dispatch evidence: inspect, never overwrite or relaunch')
        save()
        try:
            deadline=time.monotonic()+8*3600
            while True:
                for name,digest in inputs.items():
                    if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
                        raise ValueError('Registered input changed: '+name)
                status=json.loads(remote('status'))
                if any(j['id']==plan['id'] for j in status['jobs']):
                    raise ValueError('Target job already exists; no duplicate dispatch')
                predecessor=next(j for j in status['jobs'] if j['id']=='sketch5-aux-risk-guard-v1')
                if predecessor['status'] not in ('running','queued','completed','failed'):
                    raise ValueError('Predecessor status unverified: '+predecessor['status'])
                if predecessor['status']=='failed':
                    raise ValueError('Predecessor failed; review infrastructure before dispatch')
                live=[j['id'] for j in status['jobs'] if j.get('processPresent') or j['status'] in ('running','queued')]
                save(waitingFor=live,predecessorStatus=predecessor['status'])
                if not live:
                    break
                if time.monotonic()>deadline:
                    raise TimeoutError('Eight-hour dispatch window expired; no launch')
                time.sleep(60)
            # The upload helper additionally takes the source lock nonblocking,
            # closing the race with any independently launched job.
            save(status='uploading after server became idle')
            upload=remote('upload',timeout=600)
            (OUT/'upload.log').write_text(upload)
            save(status='launching')
            launch=remote('run','--id',plan['id'],'--managed-lock','--',
                          '.venv/bin/python','-u','benchmarks/run_misty_study.py')
            (OUT/'launch.log').write_text(launch)
            save(status='dispatched',launch=launch.strip(),waitingFor=[])
        except BaseException as error:
            save(status='stopped; review required',error=repr(error));raise


if __name__=='__main__':main()
