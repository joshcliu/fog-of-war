"""Qualify the second-visit patch and, if reached, measure its own field results."""
from collections import deque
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
ROOT=Path('/mnt/md0/jcliu/fow-arena-route')
PRIOR=ROOT/'runs/rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0,str(PRIOR/'lane_tools'))
from field import PY, verify, write
from trap_study import acquire, interval, reserved
from install import install

PLAN=json.loads((HERE/'protocol.json').read_text())
BASE=ROOT/'release/v11-rc13'
BOT=HERE/'second-visit'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def launch(slot,args,log,env=None):
    lane,files=slot
    with log.open('x') as f:
        return subprocess.Popen(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',
            'timeout','--kill-after=10s','45m',*map(str,args)],cwd=HERE,env=env,
            stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in files))


def build(slot):
    shutil.copytree(BASE,BOT,ignore=shutil.ignore_patterns('__pycache__'))
    install(BOT)
    native=BOT/'native'
    checks=[('compile-brain',['c++','-std=c++17','-O3','-pthread',native/'brain.cpp','-o',BOT/'bin/brain']),
            ('compile-fixture',['c++','-std=c++17','-O2','-pthread','-I',native,HERE/'fixture.cpp','-o',HERE/'fixture']),
            ('check-fixture',[HERE/'fixture'])]
    for name,pkg in [('parity-stock',BASE),('parity-off',BOT)]:
        checks.append((name,[PY,'-B',PRIOR/'parity.py',pkg,PRIOR/'parity']))
    for name,cmd in checks:
        while set(slot[0])&reserved():time.sleep(30)
        write(HERE/'progress.json',dict(stage=name,lanes=[slot[0]]))
        if launch(slot,cmd,HERE/(name+'.log')).wait():
            raise RuntimeError(name)
    parity=[json.loads((HERE/(n+'.log')).read_text().splitlines()[-1]) for n in ('parity-stock','parity-off')]
    if parity[0]!=parity[1]:raise ValueError('default-off parity mismatch')
    old={line.split('  ',1)[1] for line in (BOT/'SHA256SUMS').read_text().splitlines()}
    (BOT/'SHA256SUMS').write_text(''.join(sha(BOT/n)+'  '+n+'\n' for n in sorted(old|{'native/second_visit.hpp'})))
    subprocess.run(['sha256sum','--check','--quiet','SHA256SUMS'],cwd=BOT,check=True)
    write(HERE/'build.json',dict(brain=sha(BOT/'bin/brain'),manifest=sha(BOT/'SHA256SUMS'),parity=parity[0]))
    for op in ('v10-rc19','v9-rc3'):
        src=ROOT/'src/runner.py';directory=HERE/'runners'/op;directory.mkdir(parents=True)
        txt=src.read_text()
        if "else 'v7'" not in txt:raise ValueError('Unknown opponent label')
        (directory/'runner.py').write_text(txt.replace("else 'v7'",f"else '{op}'"))
        shutil.copy2(ROOT/'src/referee.py',directory/'referee.py')


def stage(name,slots,share):
    safety=name=='mechanism'
    seeds=PLAN['seeds']
    opponents=['v10-rc19'] if safety else ['v10-rc19','v9-rc3']
    arms=['priced'] if safety else ['priced','rc13']
    pairs=4 if safety else 12
    for op in opponents:
        for d in ('logs','games','metrics'):(HERE/name/op/d).mkdir(parents=True)
    tasks=deque((p,op,c,a) for p in range(pairs) for op in opponents for c in ('white','black')
                for a in (arms if p%2==0 else arms[::-1]))
    rows={};active={};failures=[];next_scale=0
    while tasks or active:
        for idx,(proc,path,identity) in list(active.items()):
            if proc.poll() is None:continue
            del active[idx]
            p,op,c,a,seed=identity
            try:
                row=json.loads(path.read_text())
                if (proc.returncode or row['infra'] or row['failedSide'] is not None or row['points'] not in (0,.5,1)
                    or (row['arm'],row['pair'],row['color'],row['candidateSeed'],row['opponentSeed'])!=(a,p,c,seed,seed+1000000)
                    or row['reason'] not in ('King capturable','No legal moves','50-move rule','Threefold repetition','Move limit reached')):
                    raise ValueError(row)
                rows[p,op,c,a]=row
            except Exception as e:
                failures.append([str(path),repr(e)]);tasks.clear()
        if tasks and len(slots)<4 and time.monotonic()>=next_scale:
            slots.extend(acquire(4-len(slots),[cpu for slot,_ in slots for cpu in slot]))
            next_scale=time.monotonic()+45
        busy=reserved() if tasks and len(active)<len(slots) else set()
        for i,slot in enumerate(slots):
            if not tasks:break
            if i in active or busy.intersection(slot[0]):continue
            p,op,c,a=tasks.popleft();seed=seeds['mechanism' if safety else op]+p
            d=HERE/name/op;stem=f'{a}-{p:03d}-{c}';lane=','.join(map(str,slot[0]))
            args=[PY,'-B',HERE/'runners'/op/'runner.py','game','--out',d,'--arm',a,'--pair',p,
                  '--color',c,'--cpus',lane,'--python',PY,'--candidate',BOT if a=='priced' else BASE,
                  '--opponent',ROOT/'release'/op,'--candidate-seed',seed,'--opponent-seed',seed+1000000,
                  '--base',45 if safety else 180,'--increment',1 if safety else 2,'--opponent-metrics',1]
            if a=='priced':args+=['--env','FOW_SECOND_VISIT_DRAW='+str(share)]
            active[i]=(launch(slot,args,d/'logs'/(stem+'.log')),d/'games'/(stem+'.row.json'),(p,op,c,a,seed))
        write(HERE/'progress.json',dict(stage=name,completed=len(rows),queued=len(tasks),active=len(active),
                                        lanes=[s for s,_ in slots],failures=failures))
        if active or tasks:time.sleep(6)
    if failures:raise ValueError(failures)
    report={}
    for op in opponents:
        report[op]={}
        for a in arms:
            scores=[[rows[p,op,c,a]['points'] for c in ('white','black')] for p in range(pairs)]
            counts=[]
            for p in range(pairs):
                for c in ('white','black'):
                    trace=HERE/name/op/'metrics'/f'{a}-{p:03d}-{c}.candidate.jsonl'
                    turns=[json.loads(l) for l in trace.read_text().splitlines()]
                    if not turns:raise ValueError(('missing telemetry',trace))
                    counts.append(max(r.get('secondVisitLeavesTotal',0) for r in turns))
            all_scores=[v for pair in scores for v in pair]
            report[op][a]=dict(games=len(all_scores),points=sum(all_scores),wins=all_scores.count(1),draws=all_scores.count(.5),
                white=sum(x[0] for x in scores),black=sum(x[1] for x in scores),paired95=interval([sum(x)/2 for x in scores]),
                gamesWithPrice=sum(n>0 for n in counts),pricedLeaves=sum(counts))
        if not safety:
            deltas=[sum(rows[p,op,c,'priced']['points']-rows[p,op,c,'rc13']['points'] for c in ('white','black'))/2 for p in range(pairs)]
            report[op]['uplift']=dict(mean=statistics.mean(deltas),paired95=interval(deltas))
    write(HERE/name/'scores.json',report)
    return report


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid()),f)
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected environment override')
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/n)!=h:raise ValueError(n)
    for n,h in PLAN['sourceHashes'].items():verify(ROOT/'release'/n,h)
    for n,h in [('runner.py','6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1'),
                ('referee.py','2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be')]:
        if sha(ROOT/'src'/n)!=h:raise ValueError(n)
    audit=json.loads((HERE/'archive-grade.json').read_text())
    if not audit['passed']:raise ValueError('No archive qualification')
    slots=[]
    while not slots:
        write(HERE/'progress.json',{'stage':'waiting for free build lane'})
        slots=acquire(1,[])
        if not slots:time.sleep(35)
    build(slots[0])
    m=stage('mechanism',slots,audit['coefficient'])['v10-rc19']['priced']
    if m['gamesWithPrice']<2 or m['pricedLeaves']<16:
        write(HERE/'decision.json',dict(result='insufficient search exposure',mechanism=m));return
    field=stage('screen',slots,audit['coefficient'])
    a,b=field['v10-rc19'],field['v9-rc3']
    passed=(a['priced']['points']>=16 and a['priced']['wins']>=15 and
        a['priced']['wins']>a['rc13']['wins'] and a['uplift']['mean']>0 and
        b['priced']['points']>=14 and b['uplift']['mean']>=0)
    write(HERE/'decision.json',dict(result='qualifies for fresh field confirmation' if passed else 'screen below gate'))


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',dict(error=repr(e)));raise
