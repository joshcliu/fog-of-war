"""Schedule a fresh finite prospective fork study without occupying earlier jobs' lanes."""
from collections import Counter, defaultdict, deque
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

PLAN=json.loads((HERE/'protocol.json').read_text())


def launch(slot,args,log):
    lane,handles=slot
    prefix=['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout','--kill-after=15s','75m']
    with log.open('x') as stream:
        return subprocess.Popen([*prefix,str(PY),'-B',str(HERE/'lab.py'),*map(str,args)],cwd=HERE,
            stdout=stream,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in handles))


def grade(rows):
    totals=defaultdict(Counter);paired=defaultdict(list);signs=Counter();forks=unserved=0
    values={}
    for r in rows:
        scores={}
        for arm,v in r['endings'].items():
            points=.5 if v['result']=='1/2-1/2' else float((v['result']=='1-0')==(r['color']=='white'))
            if v['result'] not in ('1-0','0-1','1/2-1/2'):raise ValueError(v)
            scores[arm]=points;totals[arm]['points']+=points
            totals[arm][{1:'wins',.5:'draws',0:'losses'}[points]]+=1
            totals[arm][r['color']+'Points']+=points
        delta=scores['alternative']-scores['stock']
        if r['forked']:
            signs['gained' if delta>0 else 'cost' if delta<0 else 'tied']+=1
            forks+=1
        unserved+=r['unserved'] is not None
        paired[r['pair']].append(delta)
    pairs=list(paired.values())
    if len(pairs)!=40 or any(len(x)!=2 for x in pairs):raise ValueError('Missing paired entrants')
    rng=random.Random(278930)
    estimates=sorted(sum(sum(x) for x in rng.choices(pairs,k=40))/80 for _ in range(10000))
    return dict(entrants=len(rows),served=forks,unserved=unserved,arm=totals,forks=signs,
        meanDifference95=[estimates[249],estimates[9749]],advanced=(forks>=8 and
        totals['alternative']['points']-totals['stock']['points']>=4 and totals['alternative']['wins']>totals['stock']['wins']))


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    manifest=json.loads((HERE/'inputs.json').read_text())
    for n,h in manifest['files'].items():
        if hashlib.sha256((HERE/n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    for n,h in manifest['existingRemote'].items():
        if hashlib.sha256(Path(n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected launch overrides')
    for n,h in PLAN['packages'].items():verify(ARENA/'release'/n,h)
    before=ARENA/'runs/rc13-risk-override-forks-20261129-v2'
    while not (before/'decision.json').is_file():
        if (before/'error.json').exists():raise RuntimeError('Earlier fork harness stopped for review')
        write(HERE/'progress.json',dict(stage='waiting for the 20 earlier forks',completed=0,lanes=[]))
        time.sleep(45)
    LEASES.mkdir(exist_ok=True)
    slots=[]
    while not slots:
        write(HERE/'progress.json',dict(stage='waiting for a free build lane',completed=0,lanes=[]))
        slots=acquire(1,[])
        if not slots:time.sleep(45)
    write(HERE/'progress.json',dict(stage='build and parity',lanes=[slots[0][0]],completed=0))
    if launch(slots[0],['build'],HERE/'build.log').wait():raise RuntimeError('Build or parity failed')
    for c in ('white','black'):
        d=HERE/('fixture-'+c);d.mkdir()
        if launch(slots[0],['fixture',-1,c,d],d/'worker.log').wait():raise RuntimeError(('Twin fixture failed',c))
    names=[(i,c) for i in range(40) for c in ('white','black')]
    random.Random(641778).shuffle(names);queue=deque(names);active={};done=[];errors=[];sample=0
    while active or queue:
        for index,(w,d) in list(active.items()):
            if w.poll() is None:continue
            del active[index]
            if w.returncode or not (d/'result.json').exists():errors.append(d.name)
            else:
                value=json.loads((d/'result.json').read_text());done.append(value)
                if any(v.get('failedSide') is not None for v in value['endings'].values()):errors.append(d.name)
                with (HERE/'closed.jsonl').open('a') as f:print(json.dumps(value),file=f)
            if errors:queue.clear()
        if queue and len(slots)<PLAN['maxLanes'] and time.monotonic()>=sample:
            slots.extend(acquire(PLAN['maxLanes']-len(slots),[u for s,_ in slots for u in s]));sample=time.monotonic()+45
        conflicts=reserved() if queue and len(active)<len(slots) else set()
        for index,slot in enumerate(slots):
            if not queue:break
            if index in active or conflicts.intersection(slot[0]):continue
            pair,c=queue.popleft();d=HERE/'starts'/f'{pair:03d}-{c}';d.mkdir(parents=True)
            active[index]=(launch(slot,['game',pair,c,d],d/'worker.log'),d)
        write(HERE/'progress.json',dict(stage='natural starts and terminal forks',completed=len(done),active=len(active),
             forks=sum(v['forked'] for v in done),waiting=len(queue),errors=errors,lanes=[s for s,_ in slots]))
        if active or queue:time.sleep(6)
    if errors or len(done)!=80:raise ValueError(('Incomplete or failed entrants',len(done),errors))
    result=grade(done);write(HERE/'decision.json',result)
    write(HERE/'progress.json',dict(stage='complete',completed=80,advanced=result['advanced'],errors=[]))


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)));raise
