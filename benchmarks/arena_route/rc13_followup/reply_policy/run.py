"""Bounded Linux replay diagnostic on idle physical lanes in the assigned half of Sketch5."""
from collections import Counter, deque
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
from trap_study import acquire,reserved
from score import grade


def launch(lane_handles, mode, destination, fixture=False):
    lane,handles=lane_handles
    command=['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',
             'timeout','45m',str(PY),'-B',str(HERE/'lab.py'),str(mode),str(destination)]
    if fixture:command.append('fixture')
    with destination.with_suffix('.log').open('x') as f:
        return subprocess.Popen(command,cwd=HERE,stdout=f,stderr=subprocess.STDOUT,
                                pass_fds=tuple(h.fileno() for h in handles))


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected bot flags')
    manifest=json.loads((HERE/'inputs.json').read_text())
    for name,sha in manifest['files'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=sha:raise ValueError(name)
    verify(ARENA/'release/v11-rc13',manifest['package'])
    cases=json.loads(gzip.decompress((HERE/'cases.json.gz').read_bytes()))
    LEASES.mkdir(exist_ok=True)
    inputs=HERE/'inputs';inputs.mkdir()
    outputs=HERE/'sealed';outputs.mkdir()
    for c in cases:
        with (inputs/(c['id']+'.json')).open('x') as f:json.dump(c,f)
    lanes=[]
    while not lanes:
        write(HERE/'progress.json',dict(stage='waiting for build lane',completed=0))
        lanes=acquire(1,[])
        if not lanes:time.sleep(45)
    write(HERE/'progress.json',dict(stage='native build/parity',lanes=[lanes[0][0]]))
    if launch(lanes[0],'build',HERE/'build.json').wait():raise RuntimeError('Build or native release parity failed')
    for color in ('white','black'):
        fixture=next(c for c in cases if c['turns'] and c['color']==color)
        dest=HERE/('contract-'+color+'.json')
        if launch(lanes[0],inputs/(fixture['id']+'.json'),dest,True).wait():raise RuntimeError('Readout failed on '+color)
        record=json.loads(dest.read_text())
        if record['status']!='sealed' or 'reach' not in record['forecast']:raise ValueError(('Missing fixture forecast',color))
    order=cases.copy()
    random.Random(313709).shuffle(order)
    queue=deque(order)
    active={};done={};errors=[];next_check=0.
    while queue or active:
        for i,(proc,c) in list(active.items()):
            if proc.poll() is None:continue
            del active[i]
            dest=outputs/(c['id']+'.json')
            if proc.returncode or not dest.exists():
                errors.append(c['id']);queue.clear();continue
            done[c['id']]=json.loads(dest.read_text())
        if queue and len(lanes)<3 and time.monotonic()>next_check:
            lanes.extend(acquire(3-len(lanes),[cpu for lane,_ in lanes for cpu in lane]))
            next_check=time.monotonic()+45
        conflicts=reserved() if queue and len(active)<len(lanes) else set()
        for i,(lane,handles) in enumerate(lanes):
            if not queue:break
            if i in active or conflicts.intersection(lane):continue
            c=queue.popleft();dest=outputs/(c['id']+'.json')
            if not c['turns']:
                row=dict(id=c['id'],status='game ended before landmark reply')
                with dest.open('x') as f:json.dump(row,f)
                done[c['id']]=row
            else:active[i]=(launch((lane,handles),inputs/(c['id']+'.json'),dest),c)
        write(HERE/'progress.json',dict(stage='forecast',completed=len(done),active=len(active),waiting=len(queue),
             errors=errors,states=Counter(x['status'] for x in done.values()),lanes=[lane for lane,_ in lanes]))
        if active or queue:time.sleep(6)
    if errors or len(done)!=72:raise RuntimeError(('Incomplete forecasts',errors,len(done)))
    # Forecasts from both colors are frozen on disk before opening the retrospective reply labels.
    answers=json.loads(gzip.decompress((HERE/'answers.json.gz').read_bytes()))
    write(HERE/'decision.json',grade(cases,done,answers))


if __name__=='__main__':
    try: main()
    except Exception as error:
        write(HERE/'error.json',dict(error=repr(error)))
        raise
