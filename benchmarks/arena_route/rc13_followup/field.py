"""Fresh natural-start matches on available node-1 lanes under a per-lane lease."""
from collections import deque
import fcntl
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
MAIN = Path('/mnt/md0/jcliu/fog-of-war')
LEASES = Path('/mnt/md0/jcliu/fow-field-lanes-20261129')
PY = MAIN/'.venv-attacker-v1/bin/python'


def write(path, obj):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj,indent=2)+'\n')
    temp.replace(path)


def active_legacy_cpus():
    reserved=set()
    # Retain inherited lane ownership between two consecutive games on a lane.
    runs=ARENA/'runs'
    receipts=[runs/name/'manifest.jsonl' for name in ('king-caution-v10','king-caution-v9','king-caution-h2h')]
    receipts.extend((runs/'walkin').glob('*/manifest.jsonl'))
    for path in receipts:
        if not path.exists(): continue
        content=path.read_text().splitlines()
        if not content: continue
        manifest=json.loads(content[-1])
        pid=manifest.get('pid')
        proc=Path('/proc')/str(pid)/'cmdline'
        if not pid or not proc.exists(): continue
        try: args=proc.read_bytes().replace(b'\0',b' ').decode(errors='replace')
        except FileNotFoundError: continue
        if path.parent.name not in args: continue
        for lane in manifest.get('lanes',[]): reserved.update(lane)
    name='sketch5-rc13-hidden-exits-2026-11-29-v1'
    status=MAIN/'results/remote-jobs'/name/'state.json'
    lanes=MAIN/'results'/name/'lanes.json'
    if status.exists() and lanes.exists() and json.loads(status.read_text())['status'] in ('queued','running'):
        for lane in json.loads(lanes.read_text())['lanes']: reserved.update(lane)
    return reserved


def lease(lane):
    held=[]
    try:
        for cpu in sorted(lane):
            f=(LEASES/f'cpu-{cpu}.lock').open('a')
            held.append(f)
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        return held
    except BlockingIOError:
        for f in held: f.close()
        return []


def verify(pkg, digest):
    archive=pkg.with_suffix('.zip')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=digest: raise ValueError(pkg)
    with zipfile.ZipFile(archive) as z:
        if z.read('SHA256SUMS')!=(pkg/'SHA256SUMS').read_bytes(): raise ValueError(pkg)
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=pkg,check=True)


def main():
    plan=json.loads((HERE/'protocol.json').read_text())
    if any(k.startswith('FOW_') for k in os.environ): raise ValueError('Unexpected bot setting')
    out=HERE/'results'
    out.mkdir(exist_ok=False)
    LEASES.mkdir(exist_ok=True)
    sys.path.insert(0,str(ARENA/'src'))
    import runner
    for pkg,digest in plan['packages'].items(): verify(ARENA/'release'/pkg,digest)
    source=(ARENA/'src/runner.py').read_text()
    for other in plan['opponents']:
        folder=out/other
        for sub in ('games','metrics','logs'): (folder/sub).mkdir(parents=True)
        (folder/'runner.py').write_text(source.replace("else 'v7'",f"else '{other}'"))
        shutil.copy2(ARENA/'src/referee.py',folder/'referee.py')
    queue=deque((p,color,other) for p in range(max(s['pairs'] for s in plan['opponents'].values()))
                for other,s in plan['opponents'].items() if p<s['pairs'] for color in ('white','black'))
    slots=[]; running={}; finished=0; problem=False; last_sample=0.
    while queue or running:
        for idx,(proc,log,path) in list(running.items()):
            code=proc.poll()
            if code is None: continue
            log.close(); del running[idx]
            row=json.loads(path.read_text()) if path.exists() else None
            if code or not row or row['infra'] or row['points'] is None:
                problem=True
            else: finished+=1
        if problem: queue.clear()
        if queue and len(slots)<plan['maxLanes'] and time.monotonic()-last_sample>=45:
            blocked=active_legacy_cpus().union(cpu for lane,_ in slots for cpu in lane)
            permitted=sorted((set(range(64,128))|set(range(192,256)))-blocked)
            if len(permitted)>=4:
                free,_=runner.pick_lanes(plan['maxLanes'],sample=2,busy_limit=.4,allowed=','.join(map(str,permitted)))
                for lane in free:
                    held=lease(lane)
                    if held: slots.append((lane,held))
                    if len(slots)>=plan['maxLanes']: break
            last_sample=time.monotonic()
        for idx,(lane,held) in enumerate(slots):
            if not queue: break
            if idx in running: continue
            pair,color,other=queue.popleft()
            spec=plan['opponents'][other];seed=spec['seed']+pair; folder=out/other
            arm=plan['arm'];stem=f'{arm}-{pair:03d}-{color}'
            log=(folder/'logs'/f'{stem}.log').open('x')
            cpus=','.join(map(str,lane))
            args=['taskset','-c',cpus,'prlimit','--as=8589934592','--','timeout','45m',str(PY),'-B',str(folder/'runner.py'),'game','--out',str(folder),'--arm',arm,
                  '--pair',str(pair),'--color',color,'--cpus',cpus,'--python',str(PY),
                  '--candidate',str(ARENA/'release'/plan['candidate']),'--opponent',str(ARENA/'release'/other),
                  '--candidate-seed',str(seed),'--opponent-seed',str(seed+1000000),
                  '--base','180','--increment','2','--opponent-metrics','1']
            proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(f.fileno() for f in held))
            running[idx]=(proc,log,folder/'games'/f'{stem}.row.json')
        write(out/'progress.json',dict(completed=finished,running=len(running),queued=len(queue),
            lanes=[x[0] for x in slots],status='draining_on_error' if problem else 'active'))
        if queue or running: time.sleep(5)
    write(out/'decision.json',dict(completed=finished,status='infrastructure_review' if problem else 'complete'))
    if problem: raise SystemExit(1)

if __name__=='__main__': main()
