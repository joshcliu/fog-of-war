"""Delegate only verified, unstarted local dispatchers. No remote worker is stopped."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from benchmarks.v8_parallel_qualification import register
from benchmarks.v6_misty_transfers.dispatch import remote

root=register.ROOT
queue=root/'results/local-dispatch'
dispatch=root/'benchmarks/v7_fresh_grid/dispatch.py'


def state(name):
    return json.loads((queue/name/'state.json').read_bytes())


def is_worker(pid,job):
    ps=subprocess.run(['ps','-p',str(pid),'-o','command='],capture_output=True,text=True)
    return ps.returncode==0 and str(dispatch) in ps.stdout and ('--job '+job+' --after ') in ps.stdout and ps.stdout.rstrip().endswith(' --worker')


def handoff():
    parent=register.JOB
    sources=[p.stem for p in register.STUDIES.values()]
    remote_jobs={j['id']:j for j in json.loads(remote('status'))['jobs']}
    if any(k in remote_jobs for k in [*sources,parent,register.first.DEPENDENCY]):
        raise RuntimeError('A component or its predecessor is already admitted. Review before moving queue entries.')
    if (queue/parent).exists():raise FileExistsError(queue/parent)
    standby={}
    for job in sources:
        row=state(job)
        if row['status']!='queued locally for Sketch5' or not is_worker(row['pid'],job):
            raise RuntimeError('Expected idle local waiter: '+job)
        if (queue/job/'registered-plan.json').read_bytes()!=(root/'benchmarks/plans'/(job+'.json')).read_bytes():
            raise ValueError('Queue protocol bytes differ: '+job)
        standby[job]=row
    suspended=[];admitted=False
    try:
        for job,r in standby.items():
            if not is_worker(r['pid'],job):raise RuntimeError('Local PID changed')
            os.kill(r['pid'],signal.SIGSTOP);suspended.append((job,r['pid']))
        # Verify the prerequisite is still absent after every local waiter has been paused.
        remote_jobs={j['id']:j for j in json.loads(remote('status'))['jobs']}
        if any(k in remote_jobs for k in [*sources,parent,register.first.DEPENDENCY]):raise RuntimeError('Admission changed')
        subprocess.run([sys.executable,str(dispatch),'--job',parent,'--after',register.first.DEPENDENCY],check=True,cwd=root)
        for _ in range(60):
            if state(parent)['status']=='queued locally for Sketch5':break
            time.sleep(.25)
        else:raise RuntimeError('Joint dispatcher has no verified queue receipt')
        admitted=True
        for job,pid in suspended:
            os.kill(pid,signal.SIGTERM);os.kill(pid,signal.SIGCONT)
        for job,r in standby.items():
            file=queue/job/'state.json'
            with (file.parent/'before-parallel-handoff.json').open('x') as f:json.dump(r,f,indent=2)
            tmp=file.with_name('handoff.tmp')
            tmp.write_text(json.dumps(dict(id=job,status='delegated to joint Sketch5 dispatcher',jointJob=parent,
                originalWaiterPid=r['pid'],jointState=str((queue/parent/'state.json').relative_to(root))),indent=2)+'\n')
            tmp.replace(file)
        print('Delegated all three unplayed registrations; active remote jobs were untouched')
    finally:
        if not admitted:
            if (queue/parent/'state.json').exists():
                joint=state(parent)
                if is_worker(joint['pid'],parent):os.kill(joint['pid'],signal.SIGTERM)
            for job,pid in suspended:
                if is_worker(pid,job):os.kill(pid,signal.SIGCONT)


if __name__=='__main__': handoff()
