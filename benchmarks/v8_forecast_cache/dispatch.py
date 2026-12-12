"""One-shot dispatch after the registered November 22 source owner finishes."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v6_misty_transfers.dispatch import remote, PYTHON

STUDY='sketch5-v8-forecast-cache-2026-11-22-v1'
PRIOR='sketch5-v8-white-history-400-2026-11-22-v2'
PLAN=Path('benchmarks/plans')/(STUDY+'.json')
LEDGER=ROOT/'results/v8-forecast-cache-dispatch-2026-11-22-v1'


def write(status,digest,**fields):
    tmp=LEDGER/'state.tmp'
    data=dict(job=STUDY,status=status,planSha256=digest,pid=os.getpid(),
              checkedAt=datetime.now(timezone.utc).isoformat(),**fields)
    tmp.write_text(json.dumps(data,indent=2)+'\n')
    tmp.replace(LEDGER/'state.json')


def submit(digest):
    while True:
        if hashlib.sha256((ROOT/PLAN).read_bytes()).hexdigest()!=digest:
            raise ValueError('Registered protocol changed')
        jobs={j['id']:j for j in json.loads(remote('status'))['jobs']}
        if STUDY in jobs:
            raise FileExistsError(f"Target already has remote status {jobs[STUDY]['status']}")
        prior=jobs[PRIOR]['status']
        if prior not in ('running','queued','completed'):
            raise RuntimeError('Previous batch requires review: '+prior)
        active=[j['id'] for j in jobs.values() if j.get('processPresent') or j['status'] in ('queued','running')]
        if prior=='completed' and not active:break
        write('waiting for Sketch5 source lock',digest,sourceOwners=active)
        time.sleep(45)
    write('uploading registered inputs',digest)
    transfer=remote('upload','--upload-plan',str(PLAN),timeout=1200)
    (LEDGER/'transfer.log').write_text(transfer)
    launch=remote('run','--id',STUDY,'--managed-lock','--',PYTHON,'-Bu','benchmarks/misty_thp/launch.py',
                  '--mode','off','--',PYTHON,'-Bu','benchmarks/v8_forecast_cache/qualify.py',str(PLAN))
    (LEDGER/'launch.log').write_text(launch)
    write('dispatched on Sketch5',digest,receipt=launch.strip())


if __name__=='__main__':
    if len(sys.argv)==1:
        LEDGER.mkdir(exist_ok=False)
        digest=hashlib.sha256((ROOT/PLAN).read_bytes()).hexdigest()
        with (LEDGER/'dispatch.log').open('x') as log:
            write('registered locally',digest)
            worker=subprocess.Popen([sys.executable,'-Bu',__file__,digest],cwd=ROOT,stdin=subprocess.DEVNULL,
                                    stdout=log,stderr=log,start_new_session=True)
        print(json.dumps(dict(pid=worker.pid,receipt=str(LEDGER/'state.json'))))
    else:
        try:submit(sys.argv[1])
        except Exception as e:
            write('dispatch stopped',sys.argv[1],error=repr(e))
            raise
