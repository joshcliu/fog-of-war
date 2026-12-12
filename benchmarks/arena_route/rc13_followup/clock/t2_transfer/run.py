"""Transfer a qualified timing policy to frozen arena opponents, on one fixed repaired RC13 binary."""
import hashlib
import json
import os
from collections import deque
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ARENA=Path('/mnt/md0/jcliu/fow-arena-route')
sys.path.insert(0,str(ARENA/'runs/rc13-castling-leaf-repair-20261130-v1/lane_tools'))
from field import PY,verify,write
from trap_study import acquire,reserved,interval
PLAN=json.loads((HERE/'protocol.json').read_text())
RELEASE=ARENA/'runs/rc13-castling-package-20261130-v1'
PACKAGE=RELEASE/'extracted'
PHASE=ARENA/'runs/clock-phase-h2h'
SPECS={'safety':dict(opponents={'v10-rc19':PLAN['seeds']['safety']},pairs=2,arms=['T2'],clock=[45,1]),
       'screen':dict(opponents={o:PLAN['seeds'][o] for o in PLAN['sourceHashes']},pairs=12,arms=['stock','T2'],clock=[180,2])}


def invoke(slot,args,log):
    lane,handles=slot
    cpus=','.join(map(str,lane))
    with log.open('x') as f:
        return subprocess.Popen(['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout',
            '--kill-after=10s','45m',str(PY),'-B',*map(str,args)],cwd=HERE,stdout=f,stderr=subprocess.STDOUT,
            pass_fds=tuple(h.fileno() for h in handles))



def matches(stage,slots):
    spec=SPECS[stage];base=HERE/stage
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
        if todo and len(slots)<4 and time.monotonic()>=next_check:
            slots.extend(acquire(4-len(slots),[cpu for lane,_ in slots for cpu in lane]))
            next_check=time.monotonic()+45
        busy=reserved() if todo and len(active)<len(slots) else set()
        for i,slot in enumerate(slots):
            if not todo:break
            if i in active or busy.intersection(slot[0]):continue
            op,p,c,arm=todo.popleft();seed=spec['opponents'][op]+p;stem=f'{arm}-{p:03d}-{c}'
            lane=','.join(map(str,slot[0]));out=base/op
            flags=[]
            for key,value in PLAN['candidates'][arm].items():flags.extend(('--env',f'{key}={value}'))
            proc=invoke(slot,[HERE/'runners'/op/'runner.py','game','--out',out,'--arm',arm,'--pair',p,
                  '--color',c,'--cpus',lane,'--python',PY,'--candidate',PACKAGE,
                  '--opponent',ARENA/'release'/op,'--candidate-seed',seed,'--opponent-seed',seed+1000000,
                  '--base',spec['clock'][0],'--increment',spec['clock'][1],'--opponent-metrics',1,*flags],out/'logs'/(stem+'.log'))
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
            delta=[a-b for a,b in zip(grouped['T2'],grouped['stock'])]
            summary[op]['difference']=dict(mean=statistics.mean(delta),paired95=interval(delta))
            win_delta=[sum((rows[op,'T2',p,c]['points']==1)-(rows[op,'stock',p,c]['points']==1) for c in ('white','black'))/2 for p in range(spec['pairs'])]
            summary[op]['difference']['win95']=interval(win_delta)
    write(base/'scores.json',summary)
    return summary

def standings():
    data={k:{} for k in ('T2','T3')}
    infra=0
    for line in (PHASE/'rows.jsonl').read_text().splitlines():
        row=json.loads(line)
        if row['infra']:
            infra+=1
            continue
        key=row['pair'],row['color']
        if key[0] not in range(100) or key[1] not in ('white','black'):
            raise ValueError(key)
        data[row['arm']].setdefault(key,row)
    return data,infra


def fresh_seeds():
    wanted={v+p+d for s in SPECS.values() for v in s['opponents'].values() for p in range(s['pairs']) for d in (0,1000000)}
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
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Inherited player settings')
    if json.loads((HERE/'inputs.json').read_text())!={n:hashlib.sha256((HERE/n).read_bytes()).hexdigest() for n in ('run.py','protocol.json')}:
        raise ValueError('Changed study inputs')
    fresh_seeds()
    while not (PHASE/'summary.json').is_file() or not (RELEASE/'full-check.json').is_file():
        for complete,pid,directory in [(PHASE/'summary.json',1188491,PHASE),(RELEASE/'full-check.json',2660969,RELEASE)]:
            if complete.is_file():continue
            proc=Path('/proc')/str(pid)
            args=(proc/'cmdline').read_bytes().decode().strip('\0').split('\0') if proc.exists() else []
            cwd=(proc/'cwd').resolve()
            if directory==PHASE:
                live=('--out' in args and (cwd/args[args.index('--out')+1]).resolve()==directory and
                      json.loads((directory/'manifest.jsonl').read_text().splitlines()[-1])['pid']==pid)
            else:
                live=cwd==directory and any(Path(x).name=='arena_check.py' for x in args)
            if not live and complete.is_file():continue
            if (directory/'full-check-error.json').is_file() or not live:
                raise ValueError(('Review missing or failed prerequisite',str(directory)))
        write(HERE/'progress.json',dict(stage='waiting for complete 400-game clock study and package check',lanes=[]))
        time.sleep(45)
    data,infra=standings()
    if infra or any(len(r)!=200 for r in data.values()):raise ValueError('Incomplete comparison or infrastructure failure')
    rows=data['T2'];exits=[k for k,r in rows.items() if r['failedSide'] is not None]
    if exits!=[(44,'black')] or rows[44,'black']['reason']!='Bot exited':raise ValueError(('Review phase forfeits',exits))
    grade=dict(points=sum(r['points'] for r in rows.values()),minimumFinalBank=min(r['candidateClock'] for r in rows.values()))
    write(HERE/'phase-gate.json',grade)
    if grade['points']<110 or grade['minimumFinalBank']<=10:
        write(HERE/'decision.json',dict(result='T2 missed phase qualification',**grade));return
    check=json.loads((RELEASE/'full-check.json').read_text()); rec=json.loads((RELEASE/'decision.json').read_text())
    if not check['passed'] or check['sha256']!=PLAN['checkpoint'] or hashlib.sha256((RELEASE/rec['archive']).read_bytes()).hexdigest()!=PLAN['checkpoint']:
        raise ValueError('Unqualified RC13 repair')
    import zipfile
    with zipfile.ZipFile(RELEASE/rec['archive']) as z:
        if z.read('SHA256SUMS')!=(PACKAGE/'SHA256SUMS').read_bytes():raise ValueError('Package manifest changed')
    subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=PACKAGE,check=True)
    for op,sha in PLAN['sourceHashes'].items():
        verify(ARENA/'release'/op,sha)
        d=HERE/'runners'/op;d.mkdir(parents=True)
        original=(ARENA/'src/runner.py').read_bytes()
        ref=ARENA/'src/referee.py'
        if hashlib.sha256(original).hexdigest()!='6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1' or hashlib.sha256(ref.read_bytes()).hexdigest()!='2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be':
            raise ValueError('Runner changed')
        (d/'runner.py').write_bytes(original.replace(b"else 'v7'",f"else '{op}'".encode()))
        shutil.copy2(ref,d/'referee.py')
    slots=[];matches('safety',slots)
    safety=list((HERE/'safety/v10-rc19/metrics').glob('*.candidate.jsonl'))
    if len(safety)!=4 or not all(any(json.loads(l).get('decisionSource')=='search' for l in f.read_text().splitlines()) for f in safety):
        raise ValueError('Missing private safety metrics')
    out=matches('screen',slots);a,b=out['v10-rc19'],out['v9-rc3']
    passed=(a['T2']['points']>=16 and a['T2']['wins']>a['stock']['wins'] and a['difference']['mean']>0 and
            b['T2']['points']>=14 and b['difference']['mean']>=0 and min(a['T2']['minimumFinalClock'],b['T2']['minimumFinalClock'])>10)
    write(HERE/'decision.json',dict(result='eligible for independent field confirmation' if passed else 'screen below gate'))
if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
