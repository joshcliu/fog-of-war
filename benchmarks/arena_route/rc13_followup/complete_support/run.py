"""Qualify and measure 48 matched private decisions on otherwise idle Sketch5 lanes."""
from collections import deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'lane_tools'))
from field import ARENA, LEASES, PY, verify, write
from trap_study import acquire, reserved
from score import grade


def launch(slot, mode, dest, fixture=False):
    lane,handles=slot
    cmd=['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',
         'timeout','--kill-after=15s','45m',str(PY),'-B',str(HERE/'lab.py'),str(mode),str(dest)]
    if fixture:cmd.append('fixture')
    with dest.with_suffix('.log').open('x') as log:
        return subprocess.Popen(cmd,cwd=HERE,stdout=log,stderr=subprocess.STDOUT,
                                pass_fds=tuple(h.fileno() for h in handles))


def load_gz(name):
    return json.loads(gzip.decompress((HERE/name).read_bytes()))


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unregistered bot overrides')
    manifest=json.loads((HERE/'inputs.json').read_text())
    for name,sha in manifest['files'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=sha:raise ValueError(name)
    verify(ARENA/'release/v11-rc13',manifest['package'])
    cases=load_gz('private-prefixes.json.gz')
    if len(cases)!=48 or len(set(c['id'] for c in cases))!=48:raise ValueError('Invalid cases')
    inputs=HERE/'cases';inputs.mkdir()
    outputs=HERE/'sealed';outputs.mkdir()
    for c in cases:
        with (inputs/(c['id']+'.json')).open('x') as f:json.dump(c,f)
    LEASES.mkdir(exist_ok=True)
    slots=[]
    while not slots:
        write(HERE/'progress.json',dict(stage='waiting for a build lane',completed=0))
        slots=acquire(1,[])
        if not slots:time.sleep(45)
    write(HERE/'progress.json',dict(stage='build and parity',lanes=[slots[0][0]],completed=0))
    if launch(slots[0],'build',HERE/'build.json').wait():raise ValueError('Native build / parity failed')
    for color in ('white','black'):
        c=next(c for c in cases if c['color']==color)
        if launch(slots[0],inputs/(c['id']+'.json'),HERE/('fixture-'+color+'.json'),True).wait():
            raise ValueError('Twin fixture failed '+color)
    order=list(cases);random.Random(713930).shuffle(order)
    queue=deque(order);active={};done={};errors=[];next_check=0
    while active or queue:
        for i,(proc,c) in list(active.items()):
            if proc.poll() is None:continue
            del active[i]
            dest=outputs/(c['id']+'.json')
            if proc.returncode or not dest.exists():
                errors.append(c['id']);queue.clear()
            else:done[c['id']]=json.loads(dest.read_text())
        if queue and len(slots)<4 and time.monotonic()>=next_check:
            slots.extend(acquire(4-len(slots),[cpu for lane,_ in slots for cpu in lane]))
            next_check=time.monotonic()+45
        conflicts=reserved() if queue and len(active)<len(slots) else set()
        for i,slot in enumerate(slots):
            if not queue:break
            if i in active or conflicts.intersection(slot[0]):continue
            c=queue.popleft()
            active[i]=(launch(slot,inputs/(c['id']+'.json'),outputs/(c['id']+'.json')),c)
        write(HERE/'progress.json',dict(stage='paired private decisions',completed=len(done),active=len(active),
              waiting=len(queue),errors=errors,lanes=[lane for lane,_ in slots]))
        if queue or active:time.sleep(5)
    if errors:raise RuntimeError(('Stopped on worker or provenance error',errors))
    os.sched_setaffinity(0,set(slots[0][0]))
    verdict=grade(cases,done,load_gz('grading-only.json.gz'),load_gz('grading-endings.json.gz'),
                  ARENA/'release/v11-rc13/bin/stockfish14')
    write(HERE/'decision.json',verdict)
    write(HERE/'progress.json',dict(stage='complete',completed=48,passed=verdict['passed'],errors=[]))


if __name__=='__main__':
    try:main()
    except Exception as error:
        write(HERE/'error.json',dict(error=repr(error)))
        raise
