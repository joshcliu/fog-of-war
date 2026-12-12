"""Sketch5-only study in an immutable workspace created specifically for this run."""
import concurrent.futures
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time

WORK = Path(__file__).resolve().parent
ARENA = Path('/mnt/md0/jcliu/fow-arena-route')
MAIN = Path('/mnt/md0/jcliu/fog-of-war')
PLAN = json.loads((WORK / 'protocol.json').read_text())
CANDIDATE = Path(PLAN['candidatePackage'])
FROZEN = Path(PLAN['opponentPackage'])
SOURCE = ARENA / 'src'
sys.path.insert(0, str(SOURCE))
import runner


def save(path, obj):
    with path.open('x') as f:
        json.dump(obj, f, indent=2)
        f.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args, log, cpus=None, env=None):
    with log.open('x') as output:
        prefix = ['taskset', '-c', ','.join(map(str, cpus))] if cpus else []
        subprocess.run([*prefix, *map(str, args)], cwd=WORK, env=env, stdout=output,
                       stderr=subprocess.STDOUT, check=True, timeout=2700)


def build(lane):
    if sha(FROZEN.with_suffix('.zip')) != PLAN['archiveSha256']:
        raise ValueError('Frozen release archive does not match submission')
    import zipfile
    with zipfile.ZipFile(FROZEN.with_suffix('.zip')) as z:
        if z.read('SHA256SUMS') != (FROZEN/'SHA256SUMS').read_bytes():
            raise ValueError('Frozen release manifest changed')
    subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd=FROZEN, check=True)
    shutil.copytree(FROZEN, CANDIDATE, ignore=shutil.ignore_patterns('__pycache__'))
    subprocess.run(['patch', '-p1', '--fuzz=0', '-i', str(WORK/'extension.patch')], cwd=CANDIDATE, check=True)
    command(['c++','-O3','-std=c++17','-pthread',CANDIDATE/'native/brain.cpp','-o',CANDIDATE/'bin/brain'],
            WORK/'build.log', lane)
    diffs = []
    with (FROZEN/'SHA256SUMS').open() as f:
        for line in f:
            digest, name = line.rstrip().split('  ',1)
            if sha(CANDIDATE/name) != digest:
                diffs.append(name)
    if set(diffs) != {'bin/brain','native/brain.cpp','native/search.hpp'}:
        raise ValueError(diffs)
    manifest = {name: sha(CANDIDATE/name) for name in diffs}
    save(WORK/'build.json',dict(frozenBrain=sha(FROZEN/'bin/brain'), changes=manifest,
                               archive=PLAN['archiveSha256'], patch=sha(WORK/'extension.patch'),
                               referee=sha(SOURCE/'referee.py'), runner=sha(SOURCE/'runner.py'),
                               stockfish=sha(FROZEN/'bin/stockfish14')))
    # Give this private research package an accurate integrity manifest.
    lines = []
    for line in (FROZEN/'SHA256SUMS').read_text().splitlines():
        _, path = line.split('  ',1)
        lines.append(f'{sha(CANDIDATE/path)}  {path}')
    (CANDIDATE/'SHA256SUMS').write_text('\n'.join(lines)+'\n')


def audit_case(idx, lane):
    case_path=ARENA/'runs/arena-top10/replay-v10/cases'/f'mtvnae8m-140-{idx}.json'
    case=json.loads(case_path.read_text())
    private={k:case[k] for k in ('id','set','turns','color')}
    # replay.py reads the safe list only after the move. No truth file or board supplied.
    private['safe']=case['safe']
    path=WORK/f'private-{idx}.json'
    save(path,private)
    command([sys.executable,'-B',WORK/'replay.py','case','--case',path,'--package',CANDIDATE,
             '--out-file',WORK/f'audit-{idx}.json','--cpus',','.join(map(str,lane)),
             '--final-bank','0','--env','FOW_AUDIT_KC4=1'],WORK/f'audit-{idx}.log',lane)


def parity(lane):
    for idx, pkg in enumerate((FROZEN,CANDIDATE)):
        command([sys.executable,'-B',WORK/'parity.py',pkg],WORK/f'parity-{idx}.json',lane)
    # Worker startup can write informational lines on stderr, compare JSON record only.
    def records(i):
        return json.loads((WORK/f'parity-{i}.json').read_text().splitlines()[-1])
    if records(0) != records(1):
        raise ValueError('Default-off fixed-round decisions or work differ')


def play(label, pair, color, lane):
    safety=label=='safety'
    base,inc = (12,.25) if safety else PLAN['clock']
    seed=(3167119001 if safety else PLAN['firstSeed'])+pair
    out=WORK/label
    prefix=f'extension-{pair:03}-{color}'
    command([sys.executable,'-B',WORK/'runner.py','game','--out',out,'--arm','extension',
             '--pair',pair,'--color',color,'--cpus',','.join(map(str,lane)),
             '--python',sys.executable,'--candidate',CANDIDATE,'--opponent',FROZEN,
             '--candidate-seed',seed,'--opponent-seed',seed+1000000,'--base',base,
             '--increment',inc,'--opponent-metrics','1','--env','FOW_TACTICAL_CONTINUE=1'],
            out/'logs'/f'{prefix}.log',lane)
    row=json.loads((out/'games'/f'{prefix}.row.json').read_text())
    if row['infra'] or row['points'] is None:
        raise ValueError(f'Infrastructure error: {row}')
    return row


def stage(label, pairs, lanes):
    out=WORK/label
    for sub in ('logs','games','metrics'):
        (out/sub).mkdir(parents=True,exist_ok=False)
    jobs=[(p,c) for p in range(pairs) for c in ('white','black')]
    import threading
    stop=threading.Event()
    def lane_work(idx):
        for p,c in jobs[idx::len(lanes)]:
            if stop.is_set():
                return
            try:
                row=play(label,p,c,lanes[idx])
                print(label,p,c,row['points'],flush=True)
            except BaseException:
                stop.set()
                raise
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(lanes)) as ex:
        list(ex.map(lane_work, range(min(len(jobs),len(lanes)))))
    rows=[json.loads(p.read_text()) for p in sorted((out/'games').glob('*.row.json'))]
    save(out/'result.json',rows)
    return rows


def main():
    if any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Unexpected inherited bot settings')
    with (MAIN/'results/.compute-slot.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        while True:
            lanes, load=runner.pick_lanes(30,busy_limit=.45,allowed='64-127,192-255')
            if len(lanes)>=3: break
            time.sleep(20)
        save(WORK/'lanes.json',dict(lanes=lanes,load=load))
        build(lanes[0])
        parity(lanes[0])
        audit_lanes=lanes[-min(6,max(1,len(lanes)//4)):]
        match_lanes=lanes[:-len(audit_lanes)]
        # Freeze a local copy of both harnesses. Only output labels/telemetry change.
        rs=(SOURCE/'replay.py').read_text().replace("KEPT_METRICS = (", "KEPT_METRICS = ('auditActions', ",1)
        (WORK/'replay.py').write_text(rs)
        gs=(SOURCE/'runner.py').read_text().replace("else 'v7'", "else 'submitted-v10'")
        (WORK/'runner.py').write_text(gs)
        shutil.copy2(SOURCE/'referee.py',WORK/'referee.py')
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(audit_lanes)) as au:
            audits=[au.submit(lambda idx=i: [audit_case(k,audit_lanes[idx]) for k in range(idx,6,len(audit_lanes))]) for i in range(len(audit_lanes))]
            safety=stage('safety',1,match_lanes)
            active=0
            for path in (WORK/'safety/metrics').glob('*.candidate.jsonl'):
                for l in path.read_text().splitlines():
                    entry=json.loads(l)
                    active+=entry.get('tacticalCompleted',0)
            if any(r['failedSide'] or r['reason'].lower().startswith(('time','bot','illegal')) for r in safety) or not active:
                raise ValueError(f'Safety gate requires clean games and observed extensions: {safety}, {active=}')
            save(WORK/'safety/gate.json',{'extensionExpansions':active,'passed':True})
            stage('screen', PLAN['pairsPerArm'], match_lanes)
            for f in audits: f.result()
    save(WORK/'finished.json',{'complete':True})


if __name__=='__main__': main()
