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
        if (r['pair'],r['color']) in values: raise ValueError('Duplicate result')
        values[r['pair'],r['color']]=[scores['alternative'],scores['stock']]
        paired[r['pair']].append(delta)
    pairs=list(paired.values())
    if len(pairs)!=PLAN['pairs'] or any(len(x)!=2 for x in pairs):raise ValueError('Missing paired entrants')
    rng=random.Random(278930)
    estimates=sorted(sum(sum(x) for x in rng.choices(pairs,k=len(pairs)))/len(rows) for _ in range(10000))
    winpairs=[sum((values[p,c][0]==1)-(values[p,c][1]==1) for c in ('white','black'))/2 for p in range(PLAN['pairs'])]
    winds=sorted(sum(rng.choices(winpairs,k=len(winpairs)))/len(winpairs) for _ in range(10000))
    return dict(winDifference95=[winds[249],winds[9749]],entrants=len(rows),served=forks,unserved=unserved,arm=totals,forks=signs,
        meanDifference95=[estimates[249],estimates[9749]])


def fresh_seeds():
    wanted={v+p+d for v in PLAN['seeds'].values() for p in range(-1,PLAN['pairs']) for d in (0,1000000)}
    for path in (ARENA/'runs').rglob('rows.jsonl'):
        if HERE in path.parents:continue
        for line in path.read_text().splitlines():
            try:r=json.loads(line)
            except json.JSONDecodeError:continue
            if isinstance(r,dict) and wanted.intersection([r.get('candidateSeed'),r.get('opponentSeed')]):
                raise ValueError(('seed already played',str(path)))
    # Match plans declare adjacent pair seeds, including the +1,000,000 opponent block.
    for path in [*(ARENA/'src').glob('**/plan*.json'),*(ARENA/'runs').glob('*/protocol.json')]:
        if HERE in path.parents:continue
        plan=json.loads(path.read_text())
        def visit(value):
            if isinstance(value,dict):
                for child in value.values():visit(child)
            elif isinstance(value,list):
                for child in value:visit(child)
            elif type(value) is int and value>1000000000:
                if any(0<=n-value-d<200 for n in wanted for d in (0,1000000)):
                    raise ValueError(('seed block already reserved',str(path),value))
        visit(plan)


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    manifest=json.loads((HERE/'inputs.json').read_text())
    for n,h in manifest['files'].items():
        if hashlib.sha256((HERE/n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    for n,h in manifest['existingRemote'].items():
        if hashlib.sha256(Path(n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected launch overrides')
    for n,h in PLAN['packages'].items():verify(ARENA/'release'/n,h)
    from choose import predict
    trained=json.loads((HERE/'model.json').read_text())
    if not trained['passed'] or hashlib.sha256((HERE/'model.json').read_bytes()).hexdigest()!=PLAN['model']:
        raise ValueError('Model gate or hash mismatch')
    for features,reference in json.loads((HERE/'serving-fixture.json').read_text()):
        if max(abs(v-w) for v,w in zip(predict(features),reference))>1.e-12:raise ValueError('Serving parity failure')
    check=ARENA/'runs/rc13-castling-package-20261130-v1'
    if not json.loads((check/'full-check.json').read_text())['passed'] or hashlib.sha256((check/'fogitos-v11-rc13-castling-fix.zip').read_bytes()).hexdigest()!=PLAN['parent']:
        raise ValueError('Repaired RC13 hash or checker mismatch')
    import zipfile
    with zipfile.ZipFile(check/'fogitos-v11-rc13-castling-fix.zip') as z:
        for line in z.read('SHA256SUMS').decode().splitlines():
            expected,n=line.split(None,1)
            if hashlib.sha256((check/'extracted'/n).read_bytes()).hexdigest()!=expected:raise ValueError(('Changed repaired source',n))
    fresh_seeds()
    LEASES.mkdir(exist_ok=True)
    slots=[]
    while not slots:
        write(HERE/'progress.json',dict(stage='waiting for a free build lane',completed=0,lanes=[]))
        slots=acquire(1,[])
        if not slots:time.sleep(45)
    write(HERE/'progress.json',dict(stage='build and parity',lanes=[slots[0][0]],completed=0))
    if launch(slots[0],['build'],HERE/'build.log').wait():raise RuntimeError('Build or parity failed')
    for op,c in zip(PLAN['seeds'],('white','black')):
        d=HERE/('fixture-'+op+'-'+c);d.mkdir()
        if launch(slots[0],['fixture',op,-1,c,d],d/'worker.log').wait():raise RuntimeError(('Identical-action fixture failed',op,c))
    names=[(op,i,c) for op in PLAN['seeds'] for i in range(PLAN['pairs']) for c in ('white','black')]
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
            op,pair,c=queue.popleft();d=HERE/'starts'/op/f'{pair:03d}-{c}';d.mkdir(parents=True)
            active[index]=(launch(slot,['game',op,pair,c,d],d/'worker.log'),d)
        write(HERE/'progress.json',dict(stage='natural starts and terminal forks',completed=len(done),active=len(active),
             forks=sum(v['forked'] for v in done),waiting=len(queue),errors=errors,lanes=[s for s,_ in slots]))
        if active or queue:time.sleep(6)
    if errors or len(done)!=len(names):raise ValueError(('Incomplete or failed entrants',len(done),errors))
    panels={op:grade([r for r in done if r['opponent']==op]) for op in PLAN['seeds']}
    a,b=panels.values()
    def uplift(panel,metric):
        return panel['arm']['alternative'][metric]-panel['arm']['stock'][metric]
    passed=min(a['served'],b['served'])>=8 and uplift(a,'wins')>=3 and uplift(a,'points')>=2 and uplift(b,'wins')>=0 and uplift(b,'points')>=0
    write(HERE/'decision.json',dict(passed=passed,panels=panels))
    write(HERE/'progress.json',dict(stage='complete',completed=len(done),advanced=passed,errors=[]))


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)));raise
