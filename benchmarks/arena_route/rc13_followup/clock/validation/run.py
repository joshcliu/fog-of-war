"""Dispatch the fixed, paired half-second trial on isolated Sketch5 lanes."""
import ast
from collections import Counter, deque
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

from clock_audit import turn_costs
from grade import COLORS, grade, self_test, tally

HERE = Path(__file__).resolve().parent
ARENA = Path('/mnt/md0/jcliu/fow-arena-route')
RUNS = ARENA/'runs'
sys.path.insert(0,str(RUNS/'rc13-castling-leaf-repair-20261130-v1/lane_tools'))
from field import PY, verify, write
from trap_study import acquire, reserved

PLAN = json.loads((HERE/'protocol.json').read_text())
RELEASE = RUNS/'rc13-castling-package-20261130-v1'
PACKAGE = RELEASE/'extracted'
NAMES = {'direct':'stock-rc13', **{o:o for o in PLAN['opponentHashes']}}
DEFAULTS = {}
ENDINGS = {'King capturable','No legal moves','50-move rule','Threefold repetition','Move limit reached'}
HARNESS = {'runner.py':'6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1',
           'referee.py':'2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def opponent_path(op):
    return PACKAGE if op=='direct' else ARENA/'release'/op


def defaults(path):
    for statement in ast.parse((path/'launch.py').read_text()).body:
        if isinstance(statement,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='DEFAULTS' for t in statement.targets):
            return ast.literal_eval(statement.value)
    raise ValueError(('Unknown launcher',path))


def seeds(spec, pair, color):
    white = spec['firstSeed']+pair
    black = white+PLAN['opponentSeedOffset']
    return (white,black) if color=='white' else (black,white)


def schedule(specs):
    todo = []
    largest = max(s['pairs'] for s in specs.values())
    for step in range(largest):
        for op,s in specs.items():
            n = s['pairs']
            if step*n//largest == (step+1)*n//largest:
                continue
            pair = step*n//largest
            for i,c in enumerate(COLORS if step%2==0 else COLORS[::-1]):
                arms = s['arms'] if (pair+i)%2==0 else s['arms'][::-1]
                for arm in arms:
                    todo.append((op,arm,pair,c))
    if len(set(todo))!=sum(2*s['pairs']*len(s['arms']) for s in specs.values()):
        raise ValueError('Invalid schedule')
    return deque(todo)


def check_seeds():
    blocks = []
    for stage in ('safety','panels'):
        for spec in PLAN[stage].values():
            for d in (0,PLAN['opponentSeedOffset']):
                first = spec['firstSeed']+d
                blocks.append((first,first+spec['pairs']))
    if any(y>z for (_,y),(z,_) in zip(sorted(blocks),sorted(blocks)[1:])):
        raise ValueError('Overlapping new seed blocks')
    def numbers(obj):
        if isinstance(obj,dict):
            for v in obj.values():yield from numbers(v)
        elif isinstance(obj,list):
            for v in obj:yield from numbers(v)
        elif type(obj) is int and obj>=1000000000:yield obj
    for p in [*(ARENA/'src').rglob('plan*.json'),*RUNS.glob('*/protocol.json'),*RUNS.glob('*/plan.json')]:
        if HERE in p.parents:continue
        plan = json.loads(p.read_text())
        width = max(500,int(plan.get('pairsPerArm',0) or 0))
        for n in numbers(plan):
            if any(n+d<b and a<n+d+width for d in (0,1000000) for a,b in blocks):
                raise ValueError(('Occupied seed range',p,n))
    wanted = sorted(n for a,b in blocks for n in range(a,b))
    pattern = r'"(?:candidateSeed|opponentSeed)"\s*:\s*(?:'+'|'.join(map(str,wanted))+r')\b'
    check = subprocess.run(['rg','--threads','1','--no-ignore','-l','-g','*.row.json','-g','rows.jsonl',
                            pattern,str(RUNS)],capture_output=True)
    if check.returncode!=1:raise ValueError(('Existing result or seed scan failure',check.stdout[:400],check.stderr[:400]))


def prepare():
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Inherited player override')
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if digest(HERE/n)!=h:raise ValueError(('Changed input',n))
    self_test(PLAN)
    check_seeds()
    archive = RELEASE/'fogitos-v11-rc13-castling-fix.zip'
    old_check = json.loads((RELEASE/'full-check.json').read_text())
    if not old_check['passed'] or old_check['sha256']!=PLAN['candidateSHA256'] or digest(archive)!=old_check['sha256']:
        raise ValueError('Changed castling-fixed RC13 release')
    with zipfile.ZipFile(archive) as z:
        if z.read('SHA256SUMS')!=(PACKAGE/'SHA256SUMS').read_bytes():raise ValueError('RC13 manifest mismatch')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=PACKAGE,check=True)
    prior = RUNS/'rc13-all-turn-clock-20261130-v1'
    if json.loads((prior/'screen/flag-readback.json').read_text())!=PLAN['arms']:
        raise ValueError('Prior native clock setting readback mismatch')
    for name,sha in HARNESS.items():
        if digest(ARENA/'src'/name)!=sha:raise ValueError(('Changed harness',name))
    for op in NAMES:
        pkg = opponent_path(op)
        if op!='direct':verify(pkg,PLAN['opponentHashes'][op])
        DEFAULTS[op] = defaults(pkg)
        dst = HERE/'runners'/op
        dst.mkdir(parents=True)
        src = (ARENA/'src/runner.py').read_text()
        if src.count("else 'v7'")!=2:raise ValueError('Unknown runner')
        (dst/'runner.py').write_text(src.replace("else 'v7'",'else '+repr(NAMES[op])))
        shutil.copyfile(ARENA/'src/referee.py',dst/'referee.py')
    if not PLAN['arms']['stock'].items()<=DEFAULTS['direct'].items():raise ValueError('Stock clock differs from release')
    write(HERE/'verified.json',dict(checkpoint=old_check['sha256'],opponents=PLAN['opponentHashes'],
          oldNativeReadback=PLAN['arms'],normalGames=len(schedule(PLAN['panels'])),safetyGames=len(schedule(PLAN['safety']))))


def launch(slot, stage, item, specs):
    op,arm,pair,color = item
    out = HERE/stage/op
    stem = f'{arm}-{pair:03d}-{color}'
    cpu = ','.join(map(str,slot[0]))
    s,o = seeds(specs[op],pair,color)
    clock = (180,2) if stage=='field' else (45,1)
    args = ['taskset','-c',cpu,'prlimit','--as=8589934592','--','timeout','--kill-after=10s','45m',
            str(PY),'-B',str(HERE/'runners'/op/'runner.py'),'game','--out',str(out),'--python',str(PY),
            '--arm',arm,'--pair',str(pair),'--color',color,'--cpus',cpu,'--candidate',str(PACKAGE),
            '--opponent',str(opponent_path(op)),'--candidate-seed',str(s),'--opponent-seed',str(o),
            '--base',str(clock[0]),'--increment',str(clock[1]),'--opponent-metrics','1']
    for k,v in PLAN['arms'][arm].items():args.extend(['--env',k+'='+v])
    with (out/'logs'/(stem+'.log')).open('x') as f:
        return subprocess.Popen(args,cwd=HERE,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,
                                pass_fds=tuple(h.fileno() for h in slot[1]))


def validate(stage,item,specs,lane):
    op,arm,pair,color = item
    other = 'black' if color=='white' else 'white'
    base = HERE/stage/op
    stem = f'{arm}-{pair:03d}-{color}'
    r = json.loads((base/'games'/(stem+'.row.json')).read_text())
    replay = base/'games'/(stem+'.json.gz')
    game = json.loads(gzip.decompress(replay.read_bytes()))
    expected_seeds = seeds(specs[op],pair,color)
    if r['infra'] or (r['arm'],r['pair'],r['color'],r['candidateSeed'],r['opponentSeed'],r['cpus'])!=(
            arm,pair,color,*expected_seeds,','.join(map(str,lane))):
        raise ValueError(('Worker or slot identity',item,r))
    pts = {'1-0':float(color=='white'),'0-1':float(color=='black'),'1/2-1/2':.5}[r['result']]
    if (game['result'],game['reason'],game[color],game[other],pts)!=(r['result'],r['reason'],arm,NAMES[op],r['points']):
        raise ValueError(('Replay identity',item))
    if r['failedSide'] is not None:
        raise ValueError(('Counted forfeit',item,r['failedSide'],r['points'],r['reason']))
    clock = (180,2) if stage=='field' else (45,1)
    if r['reason'] not in ENDINGS or game['timeControl']!={'baseSeconds':clock[0],'incrementSeconds':clock[1]}:
        raise ValueError(('Replay terminal or clock',item))
    for seat,seed,checkpoint,settings in [(color,expected_seeds[0],'fogitos-v11-rc13',DEFAULTS['direct']|PLAN['arms'][arm]),
            (other,expected_seeds[1],'fogitos-v11-rc13' if op=='direct' else 'fogitos-'+op,DEFAULTS[op])]:
        head = json.loads(game['privateDiagnostics'][seat].splitlines()[0])
        if (head['seed'],head['checkpoint'],head['settings'])!=(seed,checkpoint,settings):
            raise ValueError(('Replay seat settings',item,seat,head['checkpoint'],head['settings']))
    if stage=='field':
        _,sha = turn_costs(base,r)
    else:sha = digest(replay)
    return dict(panel=op,replaySHA256=sha,**r)


def play(stage,specs,leases):
    pending = schedule(specs)
    for op in specs:
        for sub in ('games','metrics','logs'):(HERE/stage/op/sub).mkdir(parents=True)
    rows,errors,active = [],[],{}
    next_scale = 0
    while pending or active:
        for i,(proc,item) in list(active.items()):
            if proc.poll() is None:continue
            del active[i]
            try:
                if proc.returncode:raise ValueError(('Worker exit',proc.returncode))
                row = validate(stage,item,specs,leases[i][0])
                with (HERE/stage/'verified.jsonl').open('a') as f:print(json.dumps(row),file=f)
                rows.append(row)
            except Exception as exc:
                errors.append(dict(item=item,error=repr(exc)));pending.clear()
        limit = min(PLAN['lanes'],len(pending)+len(active))
        if pending and len(leases)<limit and time.monotonic()>=next_scale:
            leases.extend(acquire(limit-len(leases),[cpu for lane,_ in leases for cpu in lane]))
            next_scale = time.monotonic()+45
        busy = reserved() if pending and len(active)<len(leases) else set()
        for i,slot in enumerate(leases):
            if not pending:break
            if i in active or busy.intersection(slot[0]):continue
            item = pending.popleft()
            active[i] = (launch(slot,stage,item,specs),item)
        scores = {op:{a:tally([r for r in rows if r['panel']==op and r['arm']==a]) for a in s['arms']} for op,s in specs.items()}
        write(HERE/'progress.json',dict(stage=stage,completed=len(rows),active=len(active),queued=len(pending),
              lanes=[lane for lane,_ in leases],scores=scores,errors=errors))
        if active or pending:time.sleep(6)
    if errors:raise ValueError(errors)
    if len(rows)!=len(schedule(specs)):raise ValueError('Incomplete stage')
    return rows


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),time=time.time()),f)
    write(HERE/'progress.json',dict(stage='preflight',active=0))
    prepare()
    leases = []
    safety = play('safety',PLAN['safety'],leases)
    write(HERE/'safety.json',dict(passed=True,games=len(safety)))
    result = grade(play('field',PLAN['panels'],leases),PLAN)
    write(HERE/'decision.json',result)
    write(HERE/'progress.json',dict(stage='complete',decision=result['decision'],games=2000))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
