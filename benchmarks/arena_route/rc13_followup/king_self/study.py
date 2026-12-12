"""Wait for the reserved RC14 decisions, then run the gated matched field screen."""
from collections import deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

from field import ARENA, LEASES, PY, verify, write
from trap_study import acquire, interval, reserved
from referee import FowBoard, fow_moves

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / 'protocol.json').read_text())
WALK = ARENA / 'runs/walkin'


def diagnostic():
    ids = PLAN['frozenCases']
    with gzip.open(WALK / 'cases.jsonl.gz', 'rt') as f:
        cases = {case['id']:case for line in f if (case := json.loads(line))['id'] in ids}
    if len(cases) != 32 or len({r['arenaId'] for r in cases.values()}) != 32:
        raise ValueError('Frozen case inventory mismatch')
    menus = {}
    for key, case in cases.items():
        board = FowBoard(case['fen'])
        moves = fow_moves(board)
        menus[key] = {move.uci() for move in moves}
        if len(menus[key]) != case['legal'] or not set(case['safe']) <= menus[key]:
            raise ValueError(('Referee menu mismatch', key))
    while True:
        arms = {}
        for arm in ('rc13', 's1'):
            rows = {}
            for line in (WALK / arm / 'rows.jsonl').read_text().splitlines():
                row = json.loads(line)
                key = row['id']
                if key not in cases:
                    continue
                case = cases[key]
                if key in rows or row['error'] or row['choice'] not in menus[key] or row['safe'] != (row['choice'] in case['safe']):
                    raise ValueError(('Invalid held-out decision', arm, key))
                rows[key] = row
            arms[arm] = rows
        ready = arms['rc13'].keys() & arms['s1'].keys()
        write(HERE / 'progress.json', dict(stage='held-out tactical replay', graded=len(ready), total=32, lanes=[]))
        if len(ready) == 32:
            break
        for arm, flag in [('s1','self.done'), ('rc13','replays2.done')]:
            if len(arms[arm]) < 32 and (WALK / flag).exists():
                raise ValueError(('Incomplete original replay study', arm))
        time.sleep(45)
    evidence = []
    for key in ids:
        item = {a:{k:arms[a][key][k] for k in ('choice','safe')} for a in arms}
        evidence.append(dict(id=key, **item))
    repaired = sum(r['s1']['safe'] and not r['rc13']['safe'] for r in evidence)
    spoiled = sum(r['rc13']['safe'] and not r['s1']['safe'] for r in evidence)
    write(HERE / 'diagnostic.json', dict(repaired=repaired, spoiled=spoiled, cases=evidence))
    return repaired - spoiled >= 3


def qualify(lane):
    for pkg, sha in PLAN['packages'].items():
        verify(ARENA / 'release' / pkg, sha)
    results = []
    for pkg in (PLAN['control'], PLAN['candidate']):
        path = HERE / ('parity-' + pkg + '.log')
        with path.open('x') as log:
            subprocess.run(['taskset','-c',','.join(map(str,lane)), 'prlimit','--as=8589934592','--',
                            str(PY),'-B',str(HERE/'parity.py'),str(ARENA/'release'/pkg)],
                           stdout=log,stderr=subprocess.STDOUT,check=True,timeout=240)
        results.append(json.loads(path.read_text().splitlines()[-1]))
    if len(results[0]) != 3 or results[0] != results[1]:
        raise ValueError('RC13/RC14 default parity failed')
    original = (ARENA / 'src/runner.py').read_text()
    if "else 'v7'" not in original:
        raise ValueError('Unexpected scoreboard source')
    for opponent in PLAN['screen']['opponents']:
        target = HERE / 'runners' / opponent
        target.mkdir(parents=True)
        (target / 'runner.py').write_text(original.replace("else 'v7'",f"else '{opponent}'"))
        shutil.copy2(ARENA / 'src/referee.py', target / 'referee.py')
    write(HERE / 'parity.json', results[0])


def start_game(folder, spec, lane, held, opponent, pair, color, arm):
    seed = spec['opponents'][opponent] + pair
    cpus = ','.join(map(str, lane))
    slot = f'{arm}-{pair:03d}-{color}'
    out = folder / opponent
    flags = []
    if arm == 's1':
        for key, val in PLAN['env'].items():
            flags.extend(('--env', f'{key}={val}'))
    pkg = PLAN['candidate'] if arm == 's1' else PLAN['control']
    args = ['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout','45m',str(PY),'-B',
            str(HERE/'runners'/opponent/'runner.py'),'game','--out',str(out),'--arm',arm,
            '--pair',str(pair),'--color',color,'--cpus',cpus,'--python',str(PY),
            '--candidate',str(ARENA/'release'/pkg),'--opponent',str(ARENA/'release'/opponent),
            '--candidate-seed',str(seed),'--opponent-seed',str(seed+1000000),
            '--base',str(spec['clock'][0]),'--increment',str(spec['clock'][1]),'--opponent-metrics','1',*flags]
    with (out / 'logs' / (slot+'.log')).open('x') as log:
        proc = subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(f.fileno() for f in held))
    return proc, out/'games'/(slot+'.row.json'), (arm,pair,color,seed,seed+1000000)


def stage(name, slots):
    spec = PLAN[name]
    folder = HERE / name
    for op in spec['opponents']:
        for sub in ('games','metrics','logs'):
            (folder/op/sub).mkdir(parents=True)
    queue = deque((op,p,c,a) for p in range(spec['pairs']) for op in spec['opponents']
                  for c in ('white','black') for a in (spec['arms'] if p%2==0 else spec['arms'][::-1]))
    active = {}
    results = {op:{a:{} for a in spec['arms']} for op in spec['opponents']}
    failures = []
    capacity_check = 0.
    while queue or active:
        for i,(proc,path,expected) in list(active.items()):
            if proc.poll() is None:
                continue
            del active[i]
            try:
                row=json.loads(path.read_text())
                if proc.returncode or row['infra'] or tuple(row[k] for k in ('arm','pair','color','candidateSeed','opponentSeed')) != expected or row['points'] not in (0,.5,1):
                    raise ValueError('Game provenance or infrastructure')
                op = path.parents[1].name
                results[op][row['arm']][row['pair'],row['color']] = row
                if row['failedSide'] or row['reason'].lower().startswith(('time','illegal','bot')):
                    raise ValueError('Game forfeit')
            except (OSError, ValueError, KeyError) as exc:
                failures.append([str(path),str(exc)])
                queue.clear()
        if queue and len(slots)<4 and time.monotonic()-capacity_check>=45:
            slots.extend(acquire(4-len(slots),[c for lane,_ in slots for c in lane]))
            capacity_check=time.monotonic()
        if queue and len(active)<len(slots):
            busy=reserved()
            for i,(lane,held) in enumerate(slots):
                if queue and i not in active and not busy.intersection(lane):
                    active[i]=start_game(folder,spec,lane,held,*queue.popleft())
        completed=sum(len(v) for by_arm in results.values() for v in by_arm.values())
        write(HERE/'progress.json',dict(stage=name,completed=completed,active=len(active),queued=len(queue),
                                       lanes=[s[0] for s in slots],failures=failures))
        if queue or active:
            time.sleep(6)
    if failures:
        raise RuntimeError(failures)
    report={}
    for op,by_arm in results.items():
        pairs={}
        report[op]={}
        for arm,rows in by_arm.items():
            scores=[r['points'] for r in rows.values()]
            pairs[arm]=[(rows[p,'white']['points']+rows[p,'black']['points'])/2 for p in range(spec['pairs'])]
            report[op][arm]=dict(games=len(rows),points=sum(scores),wdl=[scores.count(x) for x in (1,.5,0)],
                                 white=sum(r['points'] for r in rows.values() if r['color']=='white'),
                                 minFinalClock=min(r['candidateClock'] for r in rows.values()),paired95=interval(pairs[arm]))
        if 'rc13' in pairs:
            delta=[a-b for a,b in zip(pairs['s1'],pairs['rc13'])]
            report[op]['uplift']=dict(gamesPoints=report[op]['s1']['points']-report[op]['rc13']['points'],
                                      paired95=interval(delta))
    write(folder/'scores.json',report)
    return report


def main():
    if any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Unexpected inherited bot setting')
    with (HERE/'started.json').open('x') as f:
        json.dump(dict(pid=os.getpid(),time=time.time()),f)
    for name,sha in PLAN['remoteInputs'].items():
        if hashlib.sha256((ARENA/name).read_bytes()).hexdigest()!=sha:
            raise ValueError(('Input changed',name))
    if not diagnostic():
        write(HERE/'decision.json',dict(result='held-out tactical gate failed; no games'))
        return
    slots=[]
    LEASES.mkdir(exist_ok=True)
    while not slots:
        slots=acquire(1,[])
        if not slots:
            write(HERE/'progress.json',dict(stage='waiting for idle qualification lane', lanes=[]))
            time.sleep(45)
    qualify(slots[0][0])
    stage('safety',slots)
    report=stage('screen',slots)
    v10,v9,v8=(report[op] for op in ('v10-rc19','v9-rc3','v8-rc2'))
    passed=(v10['s1']['points']>=16 and v10['uplift']['gamesPoints']>0 and v9['s1']['points']>=14
            and v8['s1']['points']>=16 and v9['uplift']['gamesPoints']+v8['uplift']['gamesPoints']>=0)
    write(HERE/'decision.json',dict(result='prepare independent confirmation' if passed else 'screen below gate'))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        write(HERE/'error.json',dict(error=repr(exc)))
        raise
