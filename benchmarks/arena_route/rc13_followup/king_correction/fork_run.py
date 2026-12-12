"""Lease free Sketch5 lanes, qualify four frozen packages, and preserve every branch."""
from collections import Counter, defaultdict, deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'lane_tools'))
from trap_study import acquire, reserved
from field import ARENA, MAIN, LEASES, PY, verify, write

PLAN=json.loads((HERE/'fork_protocol.json').read_text())
CASES=json.loads(gzip.decompress((HERE/'cases.json.gz').read_bytes()))


def score(ending,color):
    if ending['result']=='1/2-1/2':
        return .5
    if ending['result'] not in ('1-0','0-1'):
        raise ValueError(ending)
    return float((ending['result']=='1-0')==(color=='white'))


def grade(results):
    by_opponent=defaultdict(list)
    for r in results:
        by_opponent[r['opponent']].append(r)
    out={}
    failures=0
    for opponent, rows in by_opponent.items():
        source=defaultdict(list)
        totals=Counter()
        signs=Counter()
        for r in rows:
            a,b=[score(r['results'][arm],r['color']) for arm in ('search','played')]
            source[r['pair']].append(a-b)
            totals['search']+=a
            totals['played']+=b
            signs['gain' if a>b else 'cost' if a<b else 'tied']+=1
            for arm,ending in r['results'].items():
                totals[f'{arm}Wins']+=int(score(ending,r['color'])==1)
                failures+=int(bool(ending.get('failedSide')))
        rng=random.Random(PLAN['bootstrapSeed'])
        groups=list(source.values())
        samples=[]
        for _ in range(10000):
            draw=rng.choices(groups,k=len(groups))
            samples.append(sum(map(sum,draw))/sum(map(len,draw)))
        samples.sort()
        out[opponent]=dict(decisions=len(rows),seedPairs=len(groups),points=totals,changes=signs,
                           gain=totals['search']-totals['played'],pairedMean95=[samples[249],samples[9749]])
    field=out['v8-rc2']['gain']+out['v9-rc3']['gain']
    return dict(arms=out,forfeits=failures,advance=not failures and out['v10-rc19']['gain']>=2 and field>=0)


def launch(lane,held,args,log_path):
    with log_path.open('x') as log:
        prefix=['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout','75m']
        return subprocess.Popen([*prefix,str(PY),'-B',str(HERE/'fork_lab.py'),*map(str,args)],cwd=HERE,
            stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(f.fileno() for f in held))


def main():
    if any(k.startswith('FOW_') for k in os.environ):
        raise RuntimeError('Unexpected worker flags')
    with (HERE/'started.json').open('x') as f:
        json.dump(dict(pid=os.getpid(),started=time.time()),f)
    manifest=json.loads((HERE/'inputs.json').read_text())
    for k,sha in manifest['inputs'].items():
        if hashlib.sha256((HERE/k).read_bytes()).hexdigest()!=sha: raise ValueError(k)
    for k,sha in manifest['existingRemote'].items():
        if hashlib.sha256(Path(k).read_bytes()).hexdigest()!=sha: raise ValueError(k)
    for name,sha in manifest['packages'].items(): verify(ARENA/'release'/name,sha)
    LEASES.mkdir(exist_ok=True)
    slots=[]
    while not slots:
        write(HERE/'progress.json',dict(stage='waiting for one free build lane',completed=0))
        slots=acquire(1,[])
        if not slots: time.sleep(40)
    lane,held=slots[0]
    write(HERE/'progress.json',dict(stage='build and parity',lanes=[lane]))
    if launch(lane,held,['build'],HERE/'build.log').wait()!=0: raise ValueError('Linux release parity or build failed')
    for color,opponent in [('white','v10-rc19'),('black','v9-rc3'),('white','v8-rc2')]:
        example=next(c for c in CASES if c['color']==color and c['opponent']==opponent)
        dest=HERE/('qualification-'+opponent)
        dest.mkdir()
        write(HERE/'progress.json',dict(stage='qualifying identical continuations',opponent=opponent))
        if launch(lane,held,['qualify',example['id'],dest],dest/'worker.log').wait()!=0: raise ValueError(str(dest))
    queue=list(CASES)
    random.Random(PLAN['orderSeed']).shuffle(queue)
    queue=deque(queue)
    active={}
    results=[]
    failures=[]
    next_allocation=0.
    while queue or active:
        for i,(proc,dest) in list(active.items()):
            if proc.poll() is None: continue
            del active[i]
            if proc.returncode or not (dest/'result.json').exists():
                failures.append(dest.name)
                queue.clear()
                continue
            row=json.loads((dest/'result.json').read_text())
            results.append(row)
            with (HERE/'closed.jsonl').open('a') as log: print(json.dumps(row),file=log)
        if queue and len(slots)<4 and time.monotonic()>next_allocation:
            slots.extend(acquire(4-len(slots),[cpu for cpus,_ in slots for cpu in cpus]))
            next_allocation=time.monotonic()+45
        conflicts=reserved() if queue and len(active)<len(slots) else set()
        for i,(lane,held) in enumerate(slots):
            if not queue: break
            if i in active or conflicts.intersection(lane): continue
            case=queue.popleft()
            dest=HERE/'forks'/case['id']
            dest.mkdir(parents=True,exist_ok=False)
            proc=launch(lane,held,['fork',case['id'],dest],dest/'worker.log')
            active[i]=(proc,dest)
        write(HERE/'progress.json',dict(stage='terminal forks',completed=len(results),running=len(active),
                                        queued=len(queue),failures=failures,lanes=[lane for lane,_ in slots]))
        if active or queue: time.sleep(6)
    if failures or {r['id'] for r in results}!={c['id'] for c in CASES}:
        raise ValueError(('incomplete fork study',failures))
    write(HERE/'decision.json',grade(results))


if __name__=='__main__':
    try: main()
    except Exception as error:
        write(HERE/'error.json',dict(error=repr(error)))
        raise
