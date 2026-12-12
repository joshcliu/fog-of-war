"""Detached, exclusive, leased-lane 2x2 field trial on the submitted opponent binaries."""
from collections import deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
from install import install
from score import ARMS,COLORS,select,summarize

HERE=Path(__file__).resolve().parent
ARENA=Path('/mnt/md0/jcliu/fow-arena-route')
RUNS=ARENA/'runs'
TOOLS=RUNS/'rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0,str(TOOLS/'lane_tools'))
from field import PY,verify,write
from trap_study import acquire,reserved
from clock_audit import turn_costs

PLAN=json.loads((HERE/'protocol.json').read_text())
RELEASE=RUNS/'rc13-castling-package-20261130-v1'
STOCK=RELEASE/'extracted'
PLAYER=HERE/'player'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slots(stage):
    sizes={'v10-rc19':2} if stage=='safety' else PLAN['pairs']
    return [(op,p,color,arm) for p in range(max(sizes.values())) for op,n in sizes.items() if p<n
            for i,color in enumerate(COLORS) for arm in [ARMS[(j+p+i)%4] for j in range(4)]]


def seed(stage,op,p):
    return PLAN['seeds']['safety' if stage=='safety' else op]+p


def prepare():
    with (HERE/'started.json').open('x') as f: json.dump(dict(pid=os.getpid(),at=time.time()),f)
    if any(k.startswith('FOW_') for k in os.environ): raise ValueError('Inherited player flags')
    for name,digest in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/name)!=digest:raise ValueError(('Changed dispatch',name))
    archive=RELEASE/'fogitos-v11-rc13-castling-fix.zip'
    check=json.loads((RELEASE/'full-check.json').read_text())
    if not check['passed'] or check['sha256']!=PLAN['checkpoint'] or sha(archive)!=PLAN['checkpoint']:
        raise ValueError('Changed or unqualified RC13')
    with zipfile.ZipFile(archive) as z:
        if z.read('SHA256SUMS')!=(STOCK/'SHA256SUMS').read_bytes():raise ValueError('Release manifest mismatch')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=STOCK,check=True)
    harness=ARENA/'src/runner.py';ref=ARENA/'src/referee.py'
    if sha(harness)!='6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1' or sha(ref)!='2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be':
        raise ValueError('Changed referee or game harness')
    for op,digest in PLAN['opponents'].items():
        verify(ARENA/'release'/op,digest)
        path=HERE/'runners'/op;path.mkdir(parents=True)
        src=harness.read_text()
        if src.count("else 'v7'")!=2:raise ValueError('Unexpected label')
        (path/'runner.py').write_text(src.replace("else 'v7'",f"else '{op}'"))
        shutil.copy2(ref,path/'referee.py')
    starts=[(stage,op,p) for stage in ('safety','screen') for op,p,_,_ in slots(stage)]
    wanted={seed(stage,op,p)+d for stage,op,p in starts for d in (0,1000000)}
    if len(wanted)!=2*len(set(starts)):raise ValueError('Overlapping seed blocks')
    def numbers(obj):
        if isinstance(obj,dict):
            for v in obj.values():yield from numbers(v)
        elif isinstance(obj,list):
            for v in obj:yield from numbers(v)
        elif type(obj) is int and obj>=1000000000:yield obj
    for p in [*(ARENA/'src').rglob('plan*.json'),*RUNS.glob('*/protocol.json'),*RUNS.glob('*/plan.json')]:
        if HERE in p.parents:continue
        for n in numbers(json.loads(p.read_text())):
            if any(0<=s-n-offset<200 for s in wanted for offset in (0,1000000)):raise ValueError(('Reserved seed',p,n))
    rx=r'"(?:candidateSeed|opponentSeed)"\s*:\s*(?:'+'|'.join(map(str,sorted(wanted)))+r')\b'
    check=subprocess.run(['rg','--threads','1','--no-ignore','-l','-g','*.row.json','-g','rows.jsonl',rx,str(RUNS)],capture_output=True)
    if check.returncode!=1:raise ValueError(('Seed check failed',check.stdout[:300],check.stderr[:300]))


def launch(slot,command,log):
    lane,locks=slot
    with log.open('x') as f:
        return subprocess.Popen(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout',
               '--kill-after=10s','45m',*map(str,command)],cwd=HERE,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
               pass_fds=tuple(h.fileno() for h in locks))


def build(slot):
    shutil.copytree(STOCK,PLAYER,ignore=shutil.ignore_patterns('__pycache__'))
    install(PLAYER)
    native=PLAYER/'native'
    checks=[('build-worker',['c++','-std=c++17','-O3','-pthread',native/'brain.cpp','-o',PLAYER/'bin/brain']),
            ('build-fixture',['c++','-std=c++17','-O2','-pthread','-I',native,HERE/'fixture.cpp','-o',HERE/'fixture']),
            ('fixture',[HERE/'fixture'])]
    for tag,pkg in [('parity-stock',STOCK),('parity-off',PLAYER)]:
        checks.append((tag,[PY,'-B',TOOLS/'parity.py',pkg,TOOLS/'parity']))
    for tag,cmd in checks:
        while reserved().intersection(slot[0]):time.sleep(25)
        write(HERE/'progress.json',dict(stage=tag,lane=slot[0]))
        if launch(slot,cmd,HERE/(tag+'.log')).wait():raise ValueError(tag)
    parity=[json.loads((HERE/(tag+'.log')).read_text().splitlines()[-1]) for tag in ('parity-stock','parity-off')]
    if parity[0]!=parity[1]:raise ValueError('Failed default-off parity')
    names={line.split(None,1)[1] for line in (STOCK/'SHA256SUMS').read_text().splitlines()}
    changed={n for n in names if sha(PLAYER/n)!=sha(STOCK/n)}
    if changed!={'native/brain.cpp','native/search.hpp','bin/brain'}:raise ValueError(('unexpected worker changes',changed))
    manifest=PLAYER/'SHA256SUMS'
    manifest.write_text(''.join(sha(PLAYER/n)+'  '+n+'\n' for n in sorted(names|{'native/material_attack.hpp'})))
    subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=PLAYER,check=True)
    write(HERE/'build.json',dict(brain=sha(PLAYER/'bin/brain'),manifest=sha(manifest),stock=PLAN['checkpoint'],parity=parity[0]))


def read_native(pid):
    todo=[pid];seen=set()
    while todo:
        n=todo.pop()
        if n in seen:continue
        seen.add(n);p=Path('/proc')/str(n)
        try:
            if (p/'exe').resolve(strict=True)==PLAYER/'bin/brain':
                env=dict(x.decode().split('=',1) for x in (p/'environ').read_bytes().split(bytes([0])) if b'=' in x and x.startswith(b'FOW_'))
                return {k:env.get(k) for k in PLAN['arms']['stock']}
            for f in (p/'task').glob('*/children'):todo.extend(map(int,f.read_text().split()))
        except (FileNotFoundError,ProcessLookupError):continue
    return None


def validate(path,code,item,stage,lane):
    op,p,color,arm=item
    r=json.loads(path.read_text())
    s=seed(stage,op,p);clock=(45,1) if stage=='safety' else (180,2)
    if code or r['infra'] or (r['arm'],r['color'],r['pair'],r['candidateSeed'],r['opponentSeed'],r['cpus'])!=(
            arm,color,p,s,s+1000000,','.join(map(str,lane))): raise ValueError(('Invalid match identity',item,code))
    replay=path.with_name(path.name.replace('.row.json','.json.gz'))
    g=json.loads(gzip.decompress(replay.read_bytes()))
    other='black' if color=='white' else 'white'
    heads={c:json.loads(g['privateDiagnostics'][c].splitlines()[0]) for c in COLORS}
    if (g[color]!=arm or g[other]!=op or heads[color]['seed']!=s or heads[other]['seed']!=s+1000000 or
            heads[color]['checkpoint']!='fogitos-v11-rc13' or heads[other]['checkpoint']!='fogitos-'+op or
            g['timeControl']!={'baseSeconds':clock[0],'incrementSeconds':clock[1]} or g['result']!=r['result'] or g['reason']!=r['reason']):
        raise ValueError(('Replay provenance',item))
    for k in ('FOW_SEARCH_CAP','FOW_CLOCK_RESERVE','FOW_CLOCK_SHARE'):
        if heads[color]['settings'][k]!=PLAN['arms'][arm][k]:raise ValueError(('Clock setting',item,k))
    points={'1-0':float(color=='white'),'0-1':float(color=='black'),'1/2-1/2':.5}
    if r['points']!=points[r['result']]:raise ValueError(('Incorrect score',item))
    if r['failedSide'] is not None:raise ValueError(('Forfeit',r['failedSide'],r['reason'],item,r['points']))
    if r['reason'] not in ('King capturable','No legal moves','Threefold repetition','50-move rule','Move limit reached'):raise ValueError(('End',item))
    if stage=='screen':turn_costs(path.parent.parent,r)
    metrics=path.parent.parent/'metrics'/path.name.replace('.row.json','.candidate.jsonl')
    turns=[json.loads(line) for line in metrics.read_text().splitlines()]
    searched=[row for row in turns if 'attackCreditUpTotal' in row and 'attackCreditDownTotal' in row]
    if not searched:raise ValueError(('Missing worker telemetry',item))
    up=max(row['attackCreditUpTotal'] for row in searched);down=max(row['attackCreditDownTotal'] for row in searched)
    if arm in ('clock','stock') and (up or down):raise ValueError(('Controls changed credit',item))
    return dict(**r,creditUp=up,creditDown=down,replaySHA256=sha(replay))


def stage(name,leases):
    schedule=slots(name)
    if len(set(schedule))!=len(schedule):raise ValueError('Duplicate slots')
    pending=deque(schedule);active={};closed={};errors=[];readback={};next_check=0
    for op in sorted({slot[0] for slot in schedule}):
        for sub in ('games','logs','metrics'):(HERE/name/op/sub).mkdir(parents=True)
    while pending or active:
        for ix,(proc,path,item) in list(active.items()):
            if proc.poll() is None:
                if item[3] not in readback:
                    settings=read_native(proc.pid)
                    if settings is not None:
                        if settings!=PLAN['arms'][item[3]]:
                            errors.append(dict(item=item,error='Wrong native settings',observed=settings));pending.clear()
                        else:readback[item[3]]=settings
                continue
            del active[ix]
            try:
                row=validate(path,proc.returncode,item,name,leases[ix][0])
                closed[item]=row
                with (HERE/name/'verified.jsonl').open('a') as f:print(json.dumps(dict(opponent=item[0],**row)),file=f)
            except Exception as exc:
                pending.clear();errors.append(dict(item=item,error=repr(exc)))
        if pending and len(leases)<6 and time.monotonic()>=next_check:
            leases.extend(acquire(6-len(leases),[c for lane,_ in leases for c in lane]))
            next_check=time.monotonic()+45
        busy=reserved() if pending and len(active)<len(leases) else set()
        for ix,slot in enumerate(leases):
            if not pending:break
            if ix in active or busy.intersection(slot[0]):continue
            item=pending.popleft();op,p,color,arm=item;s=seed(name,op,p)
            out=HERE/name/op;stem=f'{arm}-{p:03}-{color}';lane=','.join(map(str,slot[0]))
            flags=[]
            for key,v in PLAN['arms'][arm].items():flags.extend(['--env',key+'='+v])
            clock=(45,1) if name=='safety' else (180,2)
            cmd=[PY,'-B',HERE/'runners'/op/'runner.py','game','--out',out,'--python',PY,'--candidate',PLAYER,
                 '--opponent',ARENA/'release'/op,'--arm',arm,'--pair',p,'--color',color,'--cpus',lane,
                 '--candidate-seed',s,'--opponent-seed',s+1000000,'--base',clock[0],'--increment',clock[1],'--opponent-metrics',1,*flags]
            active[ix]=(launch(slot,cmd,out/'logs'/(stem+'.log')),out/'games'/(stem+'.row.json'),item)
        write(HERE/'progress.json',dict(stage=name,closed=len(closed),active=len(active),queued=len(pending),
              lanes=[s[0] for s in leases],errors=errors,verifiedSettings=readback))
        if pending or active:time.sleep(5)
    if errors or set(readback)!=set(ARMS):raise ValueError(('Stage integrity',name,errors,readback))
    write(HERE/name/'flag-readback.json',readback)
    if len(closed)!=len(schedule):raise ValueError('Incomplete field')
    return closed


def main():
    prepare();leases=[]
    while not leases:
        write(HERE/'progress.json',dict(stage='queued for build',active=0))
        leases=acquire(1,[])
        if not leases:time.sleep(30)
    build(leases[0])
    short=stage('safety',leases)
    exposure={arm:[sum(r[key] for item,r in short.items() if item[3]==arm) for key in ('creditUp','creditDown')] for arm in ARMS}
    write(HERE/'safety'/'mechanism.json',exposure)
    if any(min(exposure[a])<=0 for a in ('adaptive','both')):
        write(HERE/'decision.json',dict(selected=None,reason='safety mechanism absent',exposure=exposure))
        write(HERE/'progress.json',dict(stage='complete',reason='safety mechanism absent'));return
    scores=summarize(stage('screen',leases),PLAN['pairs'])
    chosen=select(scores)
    write(HERE/'scores.json',scores)
    write(HERE/'decision.json',dict(selectedForConfirmation=chosen,games=384))
    write(HERE/'progress.json',dict(stage='complete',selectedForConfirmation=chosen))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
