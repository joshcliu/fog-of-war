"""Run a flag-only clock comparison using the same verified RC13 archive in both arms."""
from collections import deque
import gzip
import hashlib
import json
import os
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
SPECS={'safety':dict(opponents={'v10-rc19':PLAN['seeds']['safety']},pairs=2,arms=['stock','plus'],clock=[45,1]),
       'screen':dict(opponents={k:PLAN['seeds'][k] for k in PLAN['opponents']},pairs=12,arms=['stock','plus'],clock=[180,2])}

def read_flag(pid):
    pending=[pid]
    seen=set()
    while pending:
        n=pending.pop()
        if n in seen:continue
        seen.add(n)
        p=Path('/proc')/str(n)
        try:
            if (p/'exe').resolve(strict=True)==PACKAGE/'bin/brain':
                settings={}
                for item in (p/'environ').read_bytes().split(bytes([0])):
                    key,_,value=item.partition(b'=')
                    if key.decode() in PLAN['arms']['plus']:
                        settings[key.decode()]=value.decode()
                return settings
            for child in (p/'task').glob('*/children'):
                pending.extend(map(int,child.read_text().split()))
        except (FileNotFoundError,ProcessLookupError):continue
    return None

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
    active={};rows={};errors=[];next_check=0.;readback={}
    while todo or active:
        for i,(proc,path,identity) in list(active.items()):
            if proc.poll() is None:
                mode=identity[1]
                if mode not in readback:
                    observed=read_flag(proc.pid)
                    if observed is not None:
                        if observed!=PLAN['arms'][mode]:
                            errors.append([identity,'Incorrect native worker flag']);todo.clear()
                        else:readback[mode]=observed
                continue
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
            for key,value in PLAN['arms'][arm].items():flags.extend(('--env',f'{key}={value}'))
            proc=invoke(slot,[HERE/'runners'/op/'runner.py','game','--out',out,'--arm',arm,'--pair',p,
                  '--color',c,'--cpus',lane,'--python',PY,'--candidate',PACKAGE,
                  '--opponent',ARENA/'release'/op,'--candidate-seed',seed,'--opponent-seed',seed+1000000,
                  '--base',spec['clock'][0],'--increment',spec['clock'][1],'--opponent-metrics',1,*flags],out/'logs'/(stem+'.log'))
            active[i]=proc,out/'games'/(stem+'.row.json'),(op,arm,p,c,seed)
        write(HERE/'progress.json',dict(stage=stage,closed=len(rows),active=len(active),queued=len(todo),
              lanes=[s[0] for s in slots],errors=errors))
        if todo or active:time.sleep(6)
    write(base/'flag-readback.json',readback)
    if errors or set(readback)!=set(spec['arms']):raise ValueError(('Field integrity',errors,readback))
    summary={}
    for op in spec['opponents']:
        grouped={};summary[op]={}
        for arm in spec['arms']:
            saved=[rows[op,arm,p,c] for p in range(spec['pairs']) for c in ('white','black')]
            points=[r['points'] for r in saved]
            iterations=[]; expansions=[]
            for p in range(spec['pairs']):
                for c in ('white','black'):
                    f=base/op/'metrics'/f'{arm}-{p:03d}-{c}.candidate.jsonl'
                    turns=[json.loads(line) for line in f.read_text().splitlines()]
                    searched=[r for r in turns if r.get('decisionSource')=='search' and r.get('iterations',0)>0]
                    if not searched:raise ValueError(('missing searches',str(f)))
                    iterations.append(statistics.median(t['iterations'] for t in searched))
                    expansions.append(statistics.median(t['expansions'] for t in searched))
            grouped[arm]=[(points[i]+points[i+1])/2 for i in range(0,len(points),2)]
            summary[op][arm]=dict(points=sum(points),wins=points.count(1),draws=points.count(.5),losses=points.count(0),
                white=sum(points[::2]),black=sum(points[1::2]),medianGameIterations=statistics.median(iterations),medianGameExpansions=statistics.median(expansions),paired95=interval(grouped[arm]),
                minimumFinalClock=min(r['candidateClock'] for r in saved))
        if 'stock' in grouped:
            delta=[a-b for a,b in zip(grouped['plus'],grouped['stock'])]
            summary[op]['difference']=dict(mean=statistics.mean(delta),paired95=interval(delta))
            win_delta=[sum((rows[op,'plus',p,c]['points']==1)-(rows[op,'stock',p,c]['points']==1) for c in ('white','black'))/2 for p in range(spec['pairs'])]
            summary[op]['difference']['win95']=interval(win_delta)
    write(base/'scores.json',summary)
    return summary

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


def phase_report(screen):
    from clock_audit import turn_costs
    out={}
    for op in PLAN['opponents']:
        base=screen/op
        phases={}
        minimum={arm:180.0 for arm in PLAN['arms']}
        for p in range(SPECS['screen']['pairs']):
            for color in ('white','black'):
                side=int(color=='black')
                costs={}
                for arm in PLAN['arms']:
                    stem=f'{arm}-{p:03d}-{color}'
                    row=json.loads((base/'games'/(stem+'.row.json')).read_text())
                    costs[arm]=turn_costs(base,row)[0][side]
                    bank=180.
                    for elapsed in costs[arm]:
                        bank-=elapsed
                        minimum[arm]=min(minimum[arm],bank)
                        bank+=2
                for lo,hi in ((1,10),(11,20),(21,30),(31,45),(46,60),(61,10000)):
                    stop=min(hi,len(costs['stock']),len(costs['plus']))
                    if lo>stop:continue
                    phases.setdefault(lo,[]).append([statistics.mean(costs[arm][lo-1:stop]) for arm in ('stock','plus')])
        out[op]=dict(minimumBeforeIncrement=minimum,seconds={lo:dict(matchedSeats=len(rows),
                   stock=statistics.mean(r[0] for r in rows),plus=statistics.mean(r[1] for r in rows))
                   for lo,rows in phases.items()})
    return out

def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Inherited player setting')
    for name,sha in json.loads((HERE/'inputs.json').read_text()).items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=sha:raise ValueError(('Changed input',name))
    fresh_seeds()
    import zipfile
    check=json.loads((RELEASE/'full-check.json').read_text())
    archive=RELEASE/'fogitos-v11-rc13-castling-fix.zip'
    if not check['passed'] or check['sha256']!=PLAN['checkpoint'] or hashlib.sha256(archive.read_bytes()).hexdigest()!=PLAN['checkpoint']:
        raise ValueError('Release qualification changed')
    with zipfile.ZipFile(archive) as z:
        if z.read('SHA256SUMS')!=(PACKAGE/'SHA256SUMS').read_bytes():raise ValueError('Parent manifest changed')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=PACKAGE,check=True)
    for op,sha in PLAN['opponents'].items():
        verify(ARENA/'release'/op,sha)
        d=HERE/'runners'/op;d.mkdir(parents=True)
        original=(ARENA/'src/runner.py').read_bytes()
        ref=ARENA/'src/referee.py'
        if hashlib.sha256(original).hexdigest()!='6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1' or hashlib.sha256(ref.read_bytes()).hexdigest()!='2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be':
            raise ValueError('Runner changed')
        (d/'runner.py').write_bytes(original.replace(b"else 'v7'",f"else '{op}'".encode()))
        shutil.copy2(ref,d/'referee.py')
    slots=[]
    matches('safety',slots)
    out=matches('screen',slots)
    clocks=phase_report(HERE/'screen')
    write(HERE/'game-clocks.json',clocks)
    a,b=out['v10-rc19'],out['v9-rc3']
    passed=(a['plus']['points']>=16 and a['plus']['wins']>=15 and a['plus']['wins']>a['stock']['wins'] and
            a['plus']['points']>a['stock']['points'] and b['plus']['points']>=14 and b['difference']['mean']>=0 and
            min(a['plus']['minimumFinalClock'],b['plus']['minimumFinalClock'])>10)
    write(HERE/'decision.json',dict(passed=passed,scores=out))
    write(HERE/'progress.json',dict(stage='complete',passed=passed))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
