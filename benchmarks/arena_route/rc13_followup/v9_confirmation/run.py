"""Play the 400-game RC13–v9 confirmation on exclusively leased Sketch5 lanes."""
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

HERE = Path(__file__).resolve().parent
ARENA = Path('/mnt/md0/jcliu/fow-arena-route')
RELEASE = ARENA/'runs/rc13-castling-package-20261130-v1'
PACKAGE = RELEASE/'extracted'
OPPONENT = ARENA/'release/v9-rc3'
sys.path.insert(0, str(ARENA/'runs/rc13-castling-leaf-repair-20261130-v1/lane_tools'))
from field import PY, verify, write
from trap_study import acquire, interval, reserved
from clock_audit import turn_costs

PLAN = json.loads((HERE/'protocol.json').read_text())
COLORS = ('white', 'black')


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def seed_preflight():
    first, count, offset = (PLAN[k] for k in ('firstSeed', 'pairs', 'opponentOffset'))
    wanted = {first+p+side for side in (0,offset) for p in range(count)}
    if len(wanted) != 2*count:
        raise ValueError('Overlapping candidate and opponent seeds')
    def reserved_values(value):
        if isinstance(value,dict):
            for v in value.values():yield from reserved_values(v)
        elif isinstance(value,list):
            for v in value:yield from reserved_values(v)
        elif type(value) is int and value >= 1000000000:
            yield value
    for file in [*(ARENA/'src').rglob('plan*.json'), *(ARENA/'runs').glob('*/protocol.json'), *(ARENA/'runs').glob('*/plan.json')]:
        if HERE in file.parents:continue
        p = json.loads(file.read_text())
        width = max(200, int(p.get('pairsPerArm',0) or 0))
        for value in reserved_values(p):
            if any(start <= seed < start+width for start in (value, value+offset) for seed in wanted):
                raise ValueError(('Previously reserved seeds',str(file),value))
    # Search only the two seed blocks in machine game records, including detached studies
    # whose individual game rows have yet to be rolled up into a ledger.
    pattern = r'"(?:candidateSeed|opponentSeed)"\s*:\s*(?:' + '|'.join(str(seed) for seed in sorted(wanted)) + r')\b'
    result = subprocess.run(['rg','--threads','1','--hidden','--no-ignore','-l','-g','*.row.json','-g','rows.jsonl',
                             pattern,str(ARENA/'runs')],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    if result.returncode not in (0,1) or result.stdout.strip():
        raise ValueError(('Existing games or unreadable ledger',result.stdout[:400],result.stderr[:400]))


def prepare():
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Inherited player setting')
    for name, sha in json.loads((HERE/'inputs.json').read_text()).items():
        if digest(HERE/name) != sha:raise ValueError(('Input changed',name))
    archive = RELEASE/PLAN['candidate']['archive']
    check = json.loads((RELEASE/'full-check.json').read_text())
    if not check['passed'] or check['sha256'] != PLAN['candidate']['sha256'] or digest(archive) != check['sha256']:
        raise ValueError('Unverified RC13 archive')
    with zipfile.ZipFile(archive) as z:
        if z.read('SHA256SUMS') != (PACKAGE/'SHA256SUMS').read_bytes():raise ValueError('Changed RC13 manifest')
    subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=PACKAGE,check=True)
    verify(OPPONENT,PLAN['opponent']['sha256'])
    files = {'runner.py':'6704587706060ebdd12001e869d10a9094b05834b86908b2d55ab5e27443d1c1',
             'referee.py':'2f82ac292bfad29bcb2d701b73c060d1ca8281378b4598f08a620fe5c97255be'}
    for name, sha in files.items():
        if digest(ARENA/'src'/name) != sha:raise ValueError(('Changed match harness',name))
    source = (ARENA/'src/runner.py').read_text()
    if source.count("else 'v7'") != 2:raise ValueError('Unexpected referee display-name format')
    (HERE/'runner.py').write_text(source.replace("else 'v7'", "else 'v9-rc3'"))
    shutil.copyfile(ARENA/'src/referee.py',HERE/'referee.py')
    seed_preflight()
    for name in ('games','logs','metrics'):(HERE/name).mkdir()
    write(HERE/'verified.json',dict(candidate=check['sha256'],opponent=PLAN['opponent']['sha256'],
                                    runner=digest(HERE/'runner.py'),clock=PLAN['clock'],environmentOverrides={}))


def validate(proc, pair, color, lane):
    stem = f'rc13-{pair:03d}-{color}'
    row = json.loads((HERE/'games'/(stem+'.row.json')).read_text())
    seed = PLAN['firstSeed']+pair
    expected = ('rc13',pair,color,seed,seed+PLAN['opponentOffset'],','.join(map(str,lane)))
    if proc.returncode or row['infra'] or tuple(row[k] for k in ('arm','pair','color','candidateSeed','opponentSeed','cpus')) != expected:
        raise ValueError(('Worker or provenance failure',stem,proc.returncode,row))
    outcomes = {'1-0':float(color=='white'),'0-1':float(color=='black'),'1/2-1/2':.5}
    if row['result'] not in outcomes or row['points']!=outcomes[row['result']]:raise ValueError(('Unexpected outcome',stem))
    replay = HERE/'games'/(stem+'.json.gz')
    if row['failedSide'] is None:
        _,sha = turn_costs(HERE,row)
    else:
        g=json.loads(gzip.decompress(replay.read_bytes()))
        if (row['failedSide'] not in COLORS or g.get('failedSide')!=row['failedSide'] or
                g['result']!=row['result'] or g['reason']!=row['reason'] or
                row['points']!=float(row['failedSide']!=color) or
                g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}):
            raise ValueError(('Forfeit mismatch',stem))
        sha=digest(replay)
    row['replaySha256']=sha
    return row


def standings(rows):
    def totals(group):
        scores=[r['points'] for r in group]
        return dict(games=len(scores),points=sum(scores),wins=scores.count(1),draws=scores.count(.5),losses=scores.count(0))
    return dict(overall=totals(rows),byColor={c:totals(r for r in rows if r['color']==c) for c in COLORS},
                forfeits=dict(Counter(('candidate' if r['failedSide']==r['color'] else 'opponent')+': '+r['reason']
                                      for r in rows if r['failedSide'] is not None)))


def main():
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),time=time.time()),f)
    write(HERE/'progress.json',dict(stage='verifying packages and seed availability'))
    prepare()
    todo=deque((p,c) for p in range(PLAN['pairs']) for c in (COLORS if p%2==0 else COLORS[::-1]))
    lanes=[]; active={}; rows=[]; errors=[]; next_acquire=0.
    while active or (todo and not errors):
        for lane_index,(proc,p,c) in list(active.items()):
            if proc.poll() is None:continue
            del active[lane_index]
            try:
                row=validate(proc,p,c,lanes[lane_index][0])
                with (HERE/'rows.jsonl').open('a') as log:log.write(json.dumps(row)+'\n')
                rows.append(row)
            except Exception as exc:errors.append([p,c,repr(exc)])
        if todo and not errors and len(lanes)<PLAN['limitLanes'] and time.monotonic()>=next_acquire:
            lanes.extend(acquire(PLAN['limitLanes']-len(lanes),[cpu for lane,_ in lanes for cpu in lane]))
            next_acquire=time.monotonic()+35
        occupied=reserved() if todo and not errors and len(active)<len(lanes) else set()
        for i,(lane,locks) in enumerate(lanes):
            if errors or not todo:break
            if i in active or occupied.intersection(lane):continue
            p,c=todo.popleft(); seed=PLAN['firstSeed']+p; cpus=','.join(map(str,lane))
            cmd=['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout','--kill-after=10s','45m',
                 str(PY),'-B',str(HERE/'runner.py'),'game','--out',str(HERE),'--python',str(PY),
                 '--cpus',cpus,'--candidate',str(PACKAGE),'--opponent',str(OPPONENT),'--arm','rc13',
                 '--pair',str(p),'--color',c,'--candidate-seed',str(seed),'--opponent-seed',str(seed+PLAN['opponentOffset']),
                 '--base','180','--increment','2','--opponent-metrics','1']
            with (HERE/'logs'/f'rc13-{p:03d}-{c}.log').open('x') as log:
                proc=subprocess.Popen(cmd,cwd=HERE,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in locks))
            active[i]=(proc,p,c)
        write(HERE/'progress.json',dict(stage='playing' if active else 'waiting for lanes' if todo else 'grading',
            active=len(active),queued=len(todo),lanes=[lane for lane,_ in lanes],errors=errors,**standings(rows)))
        if active or (todo and not errors):time.sleep(8)
    if errors:raise ValueError(errors)
    by_key={(r['pair'],r['color']):r for r in rows}
    if len(rows)!=2*PLAN['pairs'] or len(by_key)!=len(rows):raise ValueError('Incomplete or duplicated pair slots')
    pairs=[[by_key[p,c]['points'] for c in COLORS] for p in range(PLAN['pairs'])]
    final=standings(rows)
    final.update(pairs=len(pairs),points95=interval([sum(a)/2 for a in pairs]),
                 outrightWin95=interval([a.count(1)/2 for a in pairs]),minimumFinalClock=min(r['candidateClock'] for r in rows))
    write(HERE/'summary.json',final)
    write(HERE/'progress.json',dict(stage='complete',**final))


if __name__=='__main__':
    try:main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)));raise
