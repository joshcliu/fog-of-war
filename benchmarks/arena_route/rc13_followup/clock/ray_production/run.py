"""Run the live-engine qualification before opening private candidate matches."""
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'lane_tools'))
from field import ARENA, LEASES, PY, verify, write
from trap_study import acquire, interval, reserved

PLAN=json.loads((HERE/'protocol.json').read_text())
PRIOR=ARENA/'runs/rc13-clock-ray-lookup-20261130-v1'
STOCK=ARENA/'release/v11-rc13'
FAST=HERE/'lookup-player'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare():
    if sha(PRIOR/'decision.json')!=PLAN['parentDecision'] or sha(PRIOR/'verification.json')!=PLAN['parentVerification']:
        raise ValueError('Upstream replay receipt changed')
    if not json.loads((PRIOR/'decision.json').read_text())['advance']:raise ValueError('Unqualified upstream')
    for name,digest in PLAN['packages'].items():verify(ARENA/'release'/name,digest)
    shutil.copytree(STOCK,FAST,ignore=shutil.ignore_patterns('__pycache__'))
    for file in ['native/belief.cpp','native/lookup.hpp','bin/brain']:
        shutil.copy2(PRIOR/'candidate'/file,FAST/file)
    if sha(FAST/'bin/brain')!=PLAN['candidateBrain']:raise ValueError('Research binary mismatch')
    old=(STOCK/'SHA256SUMS').read_text().splitlines()
    listed={line.split('  ',1)[1] for line in old}|{'native/lookup.hpp'}
    new=''.join(sha(FAST/name)+'  '+name+'\n' for name in sorted(listed))
    (FAST/'SHA256SUMS').write_text(new)
    subprocess.run(['sha256sum','--check','--quiet','SHA256SUMS'],cwd=FAST,check=True)
    write(HERE/'build.json',dict(parent=PLAN['packages']['v11-rc13'],brain=sha(FAST/'bin/brain'),
          manifest=sha(FAST/'SHA256SUMS'),changed=['native/belief.cpp','native/lookup.hpp','bin/brain','SHA256SUMS']))
    runner=(ARENA/'src/runner.py').read_text()
    if "else 'v7'" not in runner:raise ValueError('Runner label convention changed')
    for name in PLAN['screen']['opponents']:
        d=HERE/'runners'/name;d.mkdir(parents=True)
        (d/'runner.py').write_text(runner.replace("else 'v7'",f"else '{name}'"))
        shutil.copy2(ARENA/'src/referee.py',d/'referee.py')


def invoke(slot,args,log):
    lane,handles=slot
    cpus=','.join(map(str,lane))
    with log.open('x') as f:
        return subprocess.Popen(['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout',
            '--kill-after=10s','45m',str(PY),'-B',*map(str,args)],cwd=HERE,stdout=f,stderr=subprocess.STDOUT,
            pass_fds=tuple(h.fileno() for h in handles))


def qualification(slot):
    sample=[];by_pair={};work={arm:0 for arm in ('lookup','stock')};repairs=work.copy()
    paths=sorted((HERE/'cases').glob('*.json'))
    if len(paths)!=12:raise ValueError('Missing private histories')
    for path in paths:
        c=json.loads(path.read_text());pair=c['pair'];color=c['color']
        order=['lookup','stock'] if (pair+int(color=='white'))%2==0 else ['stock','lookup']
        by_pair.setdefault(pair,[0.,0.])
        row=dict(pair=pair,color=color,order=order)
        for arm in order:
            while set(slot[0])&reserved():time.sleep(30)
            write(HERE/'progress.json',dict(stage='production replay',case=path.stem,arm=arm,complete=len(sample),lane=slot[0]))
            log=HERE/(path.stem+'-'+arm+'.log')
            if invoke(slot,[HERE/'replay.py',FAST if arm=='lookup' else STOCK,path],log).wait():
                raise RuntimeError(('Replay failed',arm,path.name))
            entries=[json.loads(l) for l in log.read_text().splitlines() if l.startswith('{') and '"turn"' in l]
            if len(entries)!=len(c['turns']) or [r['choice'] for r in entries]!=[t['own'] for t in c['turns']]:
                raise ValueError('Private replay receipt mismatch')
            if any(r['empty'] or r['engineFailures'] or r['beliefWeightedFailures'] for r in entries):
                raise ValueError(('Worker or evidence failure',path.name,arm))
            seconds=sum(r['beliefSeconds'] for r in entries)
            by_pair[pair][int(arm=='lookup')]+=seconds
            row[arm]=dict(seconds=seconds,engineBoards=entries[-1]['engineBoardsAll'],
                          repairs=entries[-1]['beliefRepairs'],turns=len(entries),trace=sha(log))
            work[arm]+=row[arm]['engineBoards'];repairs[arm]+=row[arm]['repairs']
        sample.append(row)
        with (HERE/'paired.jsonl').open('a') as f:print(json.dumps(row),file=f)
    groups=list(by_pair.values())
    if len(groups)!=6 or min(work.values())<=0:raise ValueError('Missing paired engine work')
    def saved(pairs):
        return 1-sum(v[1] for v in pairs)/sum(v[0] for v in pairs)
    rng=random.Random(278333)
    boot=sorted(saved(rng.choices(groups,k=6)) for _ in range(10000))
    gain=saved(groups);ci=[boot[249],boot[9749]]
    passed=gain>=.05 and ci[0]>0 and work['lookup']>=.95*work['stock'] and repairs['lookup']<=repairs['stock']
    report=dict(passed=passed,seconds=[sum(v[i] for v in groups) for i in range(2)],gain=gain,paired95=ci,
                engineBoards=work,repairs=repairs,histories=len(sample))
    write(HERE/'production.json',report)
    return passed


def matches(stage,slots):
    spec=PLAN[stage];base=HERE/stage
    for op in spec['opponents']:
        for sub in ['games','logs','metrics']:(base/op/sub).mkdir(parents=True)
    todo=deque((op,p,c,a) for p in range(spec['pairs']) for op in spec['opponents']
               for c in ('white','black') for a in (spec['arms'] if p%2 else spec['arms'][::-1]))
    active={};rows={};errors=[];next_check=0.
    while todo or active:
        for i,(proc,path,identity) in list(active.items()):
            if proc.poll() is None:continue
            del active[i]
            try:
                r=json.loads(path.read_text());op,arm,p,c,seed=identity
                if proc.returncode or r['infra'] or r['failedSide'] or r['points'] not in (0,.5,1) or (
                        r['candidateSeed'],r['opponentSeed'],r['pair'],r['color'],r['arm'])!=(seed,seed+1000000,p,c,arm):
                    raise ValueError('Match, clock or provenance failure')
                if r['reason'] not in ('King capturable','Threefold repetition','50-move rule','Move limit reached','No legal moves'):
                    raise ValueError(r['reason'])
                rows[op,arm,p,c]=r
            except Exception as e:
                errors.append([str(path),repr(e)]);todo.clear()
        if todo and len(slots)<8 and time.monotonic()>=next_check:
            slots.extend(acquire(8-len(slots),[cpu for lane,_ in slots for cpu in lane]))
            next_check=time.monotonic()+45
        busy=reserved() if todo and len(active)<len(slots) else set()
        for i,slot in enumerate(slots):
            if not todo:break
            if i in active or busy.intersection(slot[0]):continue
            op,p,c,arm=todo.popleft();seed=spec['opponents'][op]+p;stem=f'{arm}-{p:03d}-{c}'
            lane=','.join(map(str,slot[0]));out=base/op
            proc=invoke(slot,[HERE/'runners'/op/'runner.py','game','--out',out,'--arm',arm,'--pair',p,
                  '--color',c,'--cpus',lane,'--python',PY,'--candidate',FAST if arm=='lookup' else STOCK,
                  '--opponent',ARENA/'release'/op,'--candidate-seed',seed,'--opponent-seed',seed+1000000,
                  '--base',spec['clock'][0],'--increment',spec['clock'][1],'--opponent-metrics',1],out/'logs'/(stem+'.log'))
            active[i]=proc,out/'games'/(stem+'.row.json'),(op,arm,p,c,seed)
        write(HERE/'progress.json',dict(stage=stage,closed=len(rows),active=len(active),queued=len(todo),
              lanes=[s[0] for s in slots],errors=errors))
        if todo or active:time.sleep(6)
    if errors:raise ValueError(errors)
    summary={}
    for op in spec['opponents']:
        grouped={};summary[op]={}
        for arm in spec['arms']:
            saved=[rows[op,arm,p,c] for p in range(spec['pairs']) for c in ('white','black')]
            points=[r['points'] for r in saved]
            grouped[arm]=[(points[i]+points[i+1])/2 for i in range(0,len(points),2)]
            summary[op][arm]=dict(points=sum(points),wins=points.count(1),draws=points.count(.5),losses=points.count(0),
                white=sum(points[::2]),black=sum(points[1::2]),paired95=interval(grouped[arm]),
                minimumFinalClock=min(r['candidateClock'] for r in saved))
        if 'stock' in grouped:
            delta=[a-b for a,b in zip(grouped['lookup'],grouped['stock'])]
            summary[op]['difference']=dict(mean=statistics.mean(delta),paired95=interval(delta))
    write(base/'scores.json',summary)
    return summary


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected inherited setting')
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/n)!=h:raise ValueError(n)
    if sha(ARENA/'src/runner.py')!='6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1' or sha(ARENA/'src/referee.py')!='2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be':
        raise ValueError('Unknown live referee or game runner')
    prepare();slots=[]
    LEASES.mkdir(exist_ok=True)
    while not slots:
        slots=acquire(1,[])
        if not slots:
            write(HERE/'progress.json',dict(stage='waiting for replay lane'));time.sleep(40)
    if not qualification(slots[0]):
        write(HERE/'decision.json',dict(result='production speed gate failed'));return
    matches('safety',slots);report=matches('screen',slots)
    a,b,c=[report[op] for op in ('v10-rc19','v9-rc3','v8-rc2')]
    advance=(a['lookup']['points']>=16 and a['lookup']['wins']>a['stock']['wins'] and a['difference']['mean']>0
             and b['lookup']['points']>=14 and c['lookup']['points']>=16 and b['difference']['mean']+c['difference']['mean']>=0)
    write(HERE/'decision.json',dict(result='independent confirmation eligible' if advance else 'screen below gate'))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
