"""Deterministic fault tests of ownership, deadline publication and FIFO IPC."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised.transport import Supervisor,owned_processes,process_state
from benchmarks.misty_supervised.validate import validate

def gone(states):
    for pid,old in states.items():
        try:now=process_state(int(pid))
        except FileNotFoundError:continue
        if now['startTicks']==old['startTicks'] and now['state']!='Z':return False
    return True

def main():
    p=argparse.ArgumentParser();p.add_argument('--library',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);checks=[]
    def record(name,**kw):
        checks.append(dict(name=name,passed=True,**kw))
        (a.output/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
    command=[sys.executable,ROOT/'benchmarks/misty_supervised/fake_worker.py','--library',a.library,'--child']
    s=Supervisor(command)
    def play(f,budget=.15,ply=0):return s.play([],10.,.1,['a2a3','b2b3'],ply,budget,extra=f)
    def stopped():
        before=owned_processes(s.process.pid);assert len(before)>=2
        time.sleep(.05);after=owned_processes(s.process.pid)
        assert before.keys()==after.keys()
        assert all(v['state'] in ('T','t','Z') and v['cpuTicks']==before[k]['cpuTicks'] for k,v in after.items())
        return after
    try:
        move,row=play(dict(publish='b2b3',after=.4,done='a2a3',stale=True))
        assert move=='b2b3' and row['source']=='supervisor_checkpoint' and not row['workerComplete']
        assert row['decisionSeconds']<=row['budgetSeconds']+.1
        stopped();record('completed move survives native stall; worker and child suspended',row=row)
        move,row=play(dict(done='b2b3'),budget=1.2,ply=2)
        assert row['source']=='complete' and row['checkpoint']['echoPrevious']=='b2b3'
        assert row['discardedStalePackets']>=1
        record('resumed old call rejected; actual chosen move supplied to next turn',row=row)
        move,row=play(dict(publish='b2b3',done='a2a3',source='emergency'),ply=4)
        assert move=='b2b3' and row['workerComplete'] and row['source']=='supervisor_checkpoint'
        record('late emergency cannot overwrite completed policy',row=row)
        move,row=play(dict(before=.3,done='b2b3'),ply=6)
        assert move=='a2a3' and row['source']=='emergency'
        record('no current policy uses only current private legal emergency',row=row)
        play(dict(done='a2a3'),budget=1.2,ply=8)
        move,row=play(dict(done='b2b3'),budget=.02,ply=10)
        assert move=='a2a3' and row['lowClock'];stopped()
        move,row=play(dict(done='b2b3'),budget=1.2,ply=12)
        assert row['checkpoint']['echoPrevious']=='a2a3' and row['discardedStalePackets']>=1
        record('low-clock transition preserved without waking worker',row=row)
        states=stopped()
    finally:s.close()
    until=time.monotonic()+2.
    while not gone(states) and time.monotonic()<until:time.sleep(.01)
    assert gone(states);record('normal close terminates entire owned group')
    bad=Supervisor(command)
    try:
        try:bad.play([],10,.1,['a2a3'],0,.15,extra=dict(publish='h8h1'))
        except RuntimeError as e:assert 'not privately legal' in str(e)
        else:raise AssertionError('Illegal checkpoint accepted')
        assert bad.closed
        record('illegal current checkpoint rejects and cleans up')
    finally:bad.close()
    # Killing the supervisor must kill both the paused worker and its child.
    pidfile=a.output/'death-fixture.json'
    code='''import json,sys,time
from pathlib import Path
from benchmarks.misty_supervised.transport import Supervisor,owned_processes
s=Supervisor(json.loads(sys.argv[1]))
Path(sys.argv[2]).write_text(json.dumps(owned_processes(s.process.pid)))
time.sleep(10)
'''
    owner=subprocess.Popen([sys.executable,'-c',code,json.dumps(list(map(str,command))),str(pidfile)],cwd=ROOT)
    try:
        until=time.monotonic()+5
        while not pidfile.exists() and time.monotonic()<until:time.sleep(.01)
        assert pidfile.exists(),'Pdeath fixture startup failed'
        states=json.loads(pidfile.read_text());assert len(states)>=2
        owner.kill();owner.wait(timeout=2)
        until=time.monotonic()+2
        while not gone(states) and time.monotonic()<until:time.sleep(.01)
        assert gone(states),'Parent death left compute running'
        record('supervisor death terminates paused worker and engine child')
    finally:
        if owner.poll() is None:owner.kill();owner.wait()
    case=json.loads((ROOT/'benchmarks/misty_deadline_contract/private_cases/1231103-black.json').read_text())
    try:validate(case)
    except ValueError:record('clockless replay rejected before compute')
    else:raise AssertionError('Invalid replay accepted')
    (a.output/'gate.json').write_text(json.dumps(dict(passed=True,checks=len(checks),strengthEvidence=False),indent=2)+'\n')

if __name__=='__main__':main()
