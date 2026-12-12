"""Gated release experiment. Every stage writes a new ledger and never resumes a played slot."""
from collections import deque
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time


def load_file(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HERE=Path(__file__).resolve().parent
P=json.loads((HERE/'protocol.json').read_text())
RUNS=HERE.parent
ROOT=RUNS.parent
BUILD=HERE.with_name(HERE.name+'-build')
field=load_file('rc15_field',HERE/'field.py')
host=field.host
write=host.write
read=lambda path:json.loads(path.read_text())
PRE=RUNS/'rc13-clock-risk-live-forks-20261130-v1'


def verify_inputs():
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected FOW setting')
    if HERE.name!=P['id'] or P!=read(BUILD/'protocol.json'):raise ValueError('Protocol identity')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    for n,h in {P['base']:P['baseSHA256'],**P['opponentHashes']}.items():
        host.verify(ROOT/'release'/n,h)
    blocks=[]
    for first,n in [(P['seed'],P['pairs'])]+[(s['firstSeed'],s['pairs']) for panel in ('safety','screen','panels') for s in P[panel].values()]:
        for off in (0,P['opponentSeedOffset']):blocks.append((first+off,first+off+n))
    if any(b>c for (_,b),(c,_) in zip(sorted(blocks),sorted(blocks)[1:])):raise ValueError('Overlapping seeds')
    def seeds_in(obj):
        if isinstance(obj,dict):
            for v in obj.values():yield from seeds_in(v)
        elif isinstance(obj,list):
            for v in obj:yield from seeds_in(v)
        elif type(obj) is int and obj>=1000000000:yield obj
    paths=[*(ROOT/'src').rglob('plan*.json'),*RUNS.glob('*/protocol.json'),*RUNS.glob('*/plan.json')]
    for p in paths:
        if p.parent in (HERE,BUILD):continue
        config=read(p)
        for n in seeds_in(config):
            if any(a<n+max(500,int(config.get('pairsPerArm',0) or 0))+off and n+off<b
                   for a,b in blocks for off in (0,P['opponentSeedOffset'])):
                raise ValueError(('Prior registered seed overlap',p,n))
    wanted=[str(seed) for a,b in blocks for seed in range(a,b)]
    regex=r'"(?:candidateSeed|opponentSeed)"\s*:\s*(?:'+'|'.join(wanted)+r')\b'
    query=subprocess.run(['rg','--threads','1','--no-ignore','-l','-g','*.row.json','-g','rows.jsonl',regex,str(RUNS)],capture_output=True)
    if query.returncode!=1:raise ValueError(('Seed receipts overlap or scan error',query.stdout[:200],query.stderr[:200]))
    write(HERE/'preflight.json',dict(freshBlocks=blocks,packagesVerified=True))


def spawn(slot,args,path):
    cmd=['taskset','-c',','.join(map(str,slot[0])),'prlimit','--as=8589934592','--','timeout','--kill-after=15s','75m',
         host.PY,'-B',HERE/'forks.py',*map(str,args)]
    with path.open('x') as log:
        return subprocess.Popen(cmd,cwd=HERE,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in slot[1]))


def forks():
    slots=[]
    active={}
    rows=[]
    errors=[]
    try:
        while not slots:
            slots=field.available(1,[])
            if not slots:time.sleep(15)
        if spawn(slots[0],['build'],HERE/'fork-build.log').wait():raise ValueError('Snapshot build/parity')
        for color in ('white','black'):
            out=HERE/('fixture-'+color);out.mkdir()
            if spawn(slots[0],['fixture',-1,color,out],out/'worker.log').wait():raise ValueError(('Twin fixture',color))
        tasks=[(p,c) for p in range(P['pairs']) for c in ('white','black')]
        random.Random(P['seed']).shuffle(tasks)
        queue=deque(tasks);next_sample=0.
        while queue or active:
            for idx,(proc,out,p,c) in list(active.items()):
                if proc.poll() is None:continue
                del active[idx]
                try:
                    row=read(out/'result.json')
                    if (row['pair'],row['color'])!=(p,c):raise ValueError('Slot identity')
                    with (HERE/'fork-ledger.jsonl').open('a') as log:print(json.dumps(row),file=log)
                    rows.append(row)
                    if proc.returncode or any(e.get('failedSide') is not None for e in row['endings'].values()):
                        raise ValueError(('Worker or counted forfeit',row['endings']))
                except Exception as e:
                    errors.append((out.name,repr(e)));queue.clear()
            if queue and len(slots)<P['lanes'] and time.monotonic()>=next_sample:
                slots.extend(field.available(min(P['lanes']-len(slots),len(queue)),[u for s,_ in slots for u in s]))
                next_sample=time.monotonic()+45
            occupied=host.reserved() if queue and len(active)<len(slots) else set()
            for idx,slot in enumerate(slots):
                if not queue:break
                if idx in active or occupied.intersection(slot[0]):continue
                p,c=queue.popleft();out=HERE/'starts'/f'{p:03}-{c}';out.mkdir(parents=True)
                active[idx]=(spawn(slot,['game',p,c,out],out/'worker.log'),out,p,c)
            write(HERE/'progress.json',dict(stage='paired capture forks',completed=len(rows),forked=sum(r['forked'] for r in rows),
                  reviewed=sum(r['reviewed'] for r in rows),active=len(active),waiting=len(queue),errors=errors,leased=len(slots)))
            if queue or active:time.sleep(5)
        if errors or len(rows)!=len(tasks):raise ValueError(('Incomplete fork ledger',errors))
    finally:
        for _,handles in slots:
            for handle in handles:handle.close()
    grader=load_file('prior_fork_grade',PRE/'run.py')
    return grader.grade(rows)


def finish(stage,reason):
    write(HERE/'decision.json',dict(stage=stage,reason=reason))
    write(HERE/'progress.json',dict(stage='complete',decision=reason))


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),utc=time.time()),f)
    write(HERE/'progress.json',dict(stage='verifying inputs and waiting for ZIP check'))
    verify_inputs()
    while not (BUILD/'qualified.json').exists():
        if (BUILD/'error.json').exists():raise ValueError(('Build failed',read(BUILD/'error.json')))
        time.sleep(10)
    receipt=read(BUILD/'qualified.json')
    if host.digest(BUILD/'fogitos-v11-rc15-capture-review.zip')!=receipt['sha256']:raise ValueError('ZIP identity')
    write(HERE/'progress.json',dict(stage='8 safety games',detail='safety/progress.json'))
    field.run('safety',P['safety'])
    write(HERE/'progress.json',dict(stage='building and verifying twin forks'))
    paired=forks();write(HERE/'fork-decision.json',paired)
    if not paired['advanced']:return finish('fork','capture review did not qualify on prospective forks')
    write(HERE/'progress.json',dict(stage='24-game paired screen',detail='screen/progress.json'))
    screen=field.run('screen',P['screen'])['panels']['v10-rc19']['arms']
    if screen['review']['points']<15 or screen['review']['points']<=screen['base']['points']:
        return finish('screen','screen missed the score or matched-gain threshold')
    write(HERE/'progress.json',dict(stage='fresh matched field confirmation',detail='confirmation/progress.json'))
    report=field.run('confirmation',P['panels'])
    panels=report['panels'];v10=panels['v10-rc19']
    ok=(v10['arms']['review']['points']>=120 and v10['reviewPoints95'][0]>.5 and report['weightedDelta95'][0]>0
        and min(panels[x]['delta'] for x in ('v9-rc3','v8-rc2'))>=-.05 and report['minBank']>=10)
    finish('confirmation','qualifies for fresh independent replication' if ok else 'field confirmation did not qualify')


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)));raise
