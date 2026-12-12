"""Build and test the frozen quiet-trap evaluator in its own Sketch5 job directory."""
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
import zipfile

from field import ARENA, MAIN, LEASES, PY, active_legacy_cpus, lease, verify, write

HERE = Path(__file__).resolve().parent
PARENT = ARENA/'release/v11-rc13'
BOT = HERE/'private-trap'
PLAN = json.loads((HERE/'trap-protocol.json').read_text())
sys.path.insert(0,str(ARENA/'src'))
import runner


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reserved():
    # Other researchers may have started newer jobs since we queued.
    occupied = active_legacy_cpus()
    for pattern in ('*/manifest.jsonl', '*/*/manifest.jsonl'):
        for receipt in (ARENA/'runs').glob(pattern):
            lines = receipt.read_text().splitlines()
            if not lines: continue
            try:
                record = json.loads(lines[-1])
                if not record.get('pid'): continue
                cmd = (Path('/proc')/str(record['pid'])/'cmdline').read_bytes()
            except (FileNotFoundError, ProcessLookupError, json.JSONDecodeError):
                continue
            if str(receipt.parent).encode() in cmd or receipt.parent.name.encode() in cmd:
                occupied.update(cpu for lane in record.get('lanes',[]) for cpu in lane)
    return occupied


def acquire(limit, owned):
    available = (set(range(64,128)) | set(range(192,256))) - reserved() - set(owned)
    if len(available) < 4: return []
    lanes, _ = runner.pick_lanes(32,sample=2,busy_limit=.36,allowed=','.join(map(str,sorted(available))))
    slots = []
    for lane in lanes:
        handles = lease(lane)
        if handles: slots.append((lane,handles))
        if len(slots) == limit: break
    return slots


def command(args, lane, log, *, cwd=HERE, stdin=None):
    with log.open('x') as output:
        subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--',*map(str,args)],
                       stdout=output,stderr=subprocess.STDOUT,cwd=cwd,stdin=stdin,timeout=2400,check=True)


def qualify(lane):
    for name, sha in PLAN['packages'].items(): verify(ARENA/'release'/name,sha)
    shutil.copytree(PARENT,BOT,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('trap_price.hpp','reply_hazard.hpp','quiet_fit.hpp'):
        shutil.copy2(HERE/name,BOT/'native'/name)
    command(['patch','--fuzz=0','-p1','-i',HERE/'trap.patch'],lane,HERE/'patch.log',cwd=BOT)
    command(['c++','-O3','-pthread','-std=c++17','native/brain.cpp','-o','bin/brain'],lane,HERE/'build.log',cwd=BOT)
    command(['c++','-O2','-pthread','-std=c++17','-I',BOT/'native',HERE/'serving_check.cpp','-o',HERE/'serving-check'],lane,HERE/'fixture-build.log')
    with (HERE/'fixture.txt').open() as data:
        command([HERE/'serving-check',BOT/'model/policy.bin'],lane,HERE/'fixture-out.log',stdin=data)
    expected=json.loads((HERE/'reference.json').read_text())
    observed={}
    for line in (HERE/'fixture-out.log').read_text().splitlines():
        key,value=line.rsplit(' ',1)
        if key in observed: raise ValueError(key)
        observed[key]=float(value)
    error=max(abs(value-expected[key]) for key,value in observed.items())
    if len(observed)!=186 or error>1e-6: raise ValueError(('Serving differs from fit',len(observed),error))
    parity=[]
    for i, pkg in enumerate((PARENT,BOT)):
        log=HERE/f'parity-{i}.log'
        command([PY,'-B',HERE/'parity.py',pkg],lane,log)
        parity.append(json.loads(log.read_text().splitlines()[-1]))
    if parity[0]!=parity[1]: raise ValueError('Default-off parity failed')
    launcher=(BOT/'launch.py').read_text()
    if launcher.count('DEFAULTS = {')!=1: raise ValueError('Unknown launcher')
    (BOT/'launch.py').write_text(launcher.replace('DEFAULTS = {','DEFAULTS = {\n    "FOW_PRIVATE_TRAP": "1",').replace('fogitos-v11-rc13','fogitos-rc13-private-trap'))
    # Keep the package inventory exact. Only these original files may differ.
    previous={name:sha for sha,name in (line.split('  ',1) for line in (PARENT/'SHA256SUMS').read_text().splitlines())}
    changed={name for name,sha in previous.items() if digest(BOT/name)!=sha}
    if changed!={'launch.py','bin/brain','native/search.hpp','native/brain.cpp'}: raise ValueError(changed)
    names=sorted(set(previous)|{'native/'+n for n in ('trap_price.hpp','reply_hazard.hpp','quiet_fit.hpp')})
    (BOT/'SHA256SUMS').write_text(''.join(f'{digest(BOT/name)}  {name}\n' for name in names))
    with zipfile.ZipFile(BOT.with_suffix('.zip'),'x',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for name in names+['SHA256SUMS']: z.write(BOT/name,name)
    archive=digest(BOT.with_suffix('.zip'))
    verify(BOT,archive)
    write(HERE/'qualification.json',dict(packageSha256=archive,brain=digest(BOT/'bin/brain'),parity=parity[0],fixturePositions=len(observed),maximumProbabilityError=error))
    original=(ARENA/'src/runner.py').read_text()
    if original.count("else 'v7'")<1: raise ValueError('Unknown scoreboard labels')
    for name in PLAN['opponents']:
        folder=HERE/'runners'/name
        folder.mkdir(parents=True)
        (folder/'runner.py').write_text(original.replace("else 'v7'",f"else '{name}'"))
        shutil.copy2(ARENA/'src/referee.py',folder/'referee.py')


def stage(name, slots):
    spec=PLAN['stages'][name]
    folder=HERE/name
    folder.mkdir()
    queue=deque()
    for other in spec['pairs']:
        for k in ('games','metrics','logs'): (folder/other/k).mkdir(parents=True)
    for p in range(max(spec['pairs'].values())):
        for other,n in spec['pairs'].items():
            if p>=n: continue
            for color in ('white','black'):
                for arm in (spec['arms'] if p%2==0 else list(reversed(spec['arms']))):
                    queue.append((p,other,color,arm))
    active={}; rows=[]; failures=[]; last=0; fatal=False
    while queue or active:
        for idx,(proc,log,path,p,color,seed) in list(active.items()):
            if proc.poll() is None: continue
            log.close()
            del active[idx]
            row=json.loads(path.read_text()) if path.exists() else {}
            if proc.returncode or row.get('infra') or row.get('points') not in (0,.5,1) or (row.get('pair'),row.get('color'),row.get('candidateSeed'),row.get('opponentSeed'))!=(p,color,seed,seed+1000000):
                fatal=True; failures.append(str(path)); queue.clear()
            elif row.get('failedSide') or row['reason'].lower().startswith(('time','illegal','bot')):
                failures.append(str(path))
                rows.append(row)
            else: rows.append(row)
        if queue and time.monotonic()-last>=35:
            if len(slots)<PLAN['maxLanes']:
                slots.extend(acquire(PLAN['maxLanes']-len(slots),[cpu for lane,_ in slots for cpu in lane]))
            last=time.monotonic()
        conflicts=reserved() if queue and len(active)<len(slots) else set()
        for idx,(lane,held) in enumerate(slots):
            if not queue: break
            if idx in active or conflicts.intersection(lane): continue
            p,other,color,arm=queue.popleft()
            seed=spec['seed'][other]+p
            key=f'{arm}-{p:03d}-{color}'
            out=folder/other
            log=(out/'logs'/f'{key}.log').open('x')
            cpus=','.join(map(str,lane))
            args=['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout','45m',str(PY),'-B',str(HERE/'runners'/other/'runner.py'),'game',
                  '--out',str(out),'--arm',arm,'--pair',str(p),'--color',color,'--cpus',cpus,'--python',str(PY),
                  '--candidate',str(BOT if arm=='trap' else PARENT),'--opponent',str(ARENA/'release'/other),
                  '--candidate-seed',str(seed),'--opponent-seed',str(seed+1000000),'--base',str(spec['clock'][0]),'--increment',str(spec['clock'][1]),'--opponent-metrics','1']
            proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(f.fileno() for f in held))
            active[idx]=(proc,log,out/'games'/f'{key}.row.json',p,color,seed)
        write(HERE/'progress.json',dict(stage=name,completed=len(rows),active=len(active),waiting=len(queue),lanes=[s[0] for s in slots],failures=failures))
        if queue or active: time.sleep(6)
    if fatal: raise RuntimeError(f'Infrastructure/provenance error {failures}')
    summary={}
    for other,n in spec['pairs'].items():
        out=folder/other
        scores={}
        for arm in spec['arms']:
            bykey={}
            for f in (out/'games').glob(f'{arm}-*.row.json'):
                r=json.loads(f.read_text())
                bykey[r['pair'],r['color']]=r['points']
            if len(bykey)!=2*n: raise RuntimeError('Incomplete arm')
            pairs=[(bykey[p,'white']+bykey[p,'black'])/2 for p in range(n)]
            scores[arm]=pairs
            metricrows=[json.loads(line) for mf in (out/'metrics').glob(f'{arm}-*.candidate.jsonl') for line in mf.read_text().splitlines()]
            summary[other,arm]=dict(games=2*n,points=sum(bykey.values()),wdl=[list(bykey.values()).count(v) for v in (1,.5,0)],
                white=sum(bykey[p,'white'] for p in range(n)),black=sum(bykey[p,'black'] for p in range(n)),
                pricedLeaves=sum(v.get('quietTrapLeaves',0) for v in metricrows),paired95=interval(pairs))
        if 'parent' in scores:
            diff=[t-b for t,b in zip(scores['trap'],scores['parent'])]
            summary[other,'uplift']=dict(mean=statistics.mean(diff),paired95=interval(diff))
    report={o:{a:s for (e,a),s in summary.items() if e==o} for o in spec['pairs']}
    write(folder/'scores.json',dict(opponents=report,failures=failures))
    return report,failures


def interval(values):
    rng=random.Random(96713)
    samples=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(10000))
    return [samples[250],samples[9749]]


def main():
    if any(k.startswith('FOW_') for k in os.environ): raise ValueError('Unexpected engine flags')
    for name,sha in PLAN['inputs'].items():
        if digest(HERE/name)!=sha: raise ValueError(name)
    with (HERE/'started.json').open('x') as f: json.dump({'pid':os.getpid(),'time':time.time()},f)
    LEASES.mkdir(exist_ok=True)
    slots=[]
    while not slots:
        write(HERE/'progress.json',dict(stage='waiting_for_build_lane',active=0))
        slots=acquire(1,[])
        if not slots: time.sleep(35)
    write(HERE/'progress.json',dict(stage='qualification',lanes=[slots[0][0]]))
    qualify(slots[0][0])
    safety,fail=stage('safety',slots)
    if fail or not safety['v10-rc19']['trap']['pricedLeaves']:raise ValueError('Safety failed')
    screen,fail=stage('screen',slots)
    v10,v9,v8=[screen[o] for o in PLAN['opponents']]
    passes=(not fail and v10['trap']['points']>=16 and v10['uplift']['mean']>0 and
            v9['trap']['points']>=14 and v8['trap']['points']>=16 and v9['uplift']['mean']+v8['uplift']['mean']>=0)
    conclusion='screen_below_gate'
    if passes:
        final,fail=stage('confirmation',slots)
        v10,v9,v8=[final[o] for o in PLAN['opponents']]
        passes=(not fail and v10['trap']['points']>=280 and v10['uplift']['paired95'][0]>0 and
                v9['trap']['points']>=129 and v8['trap']['points']>=147 and
                v9['uplift']['mean']>=0 and v8['uplift']['mean']>=0)
        conclusion='qualified_for_independent_replication' if passes else 'confirmation_below_gate'
    write(HERE/'decision.json',dict(result=conclusion))


if __name__=='__main__':
    try: main()
    except Exception as e:
        write(HERE/'error.json',dict(exception=repr(e)))
        raise
