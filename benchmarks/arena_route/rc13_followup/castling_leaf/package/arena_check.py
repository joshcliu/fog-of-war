"""Apply the shared ZIP checker using a leased lane in this project's half of the host."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
p=Path(__file__).resolve().parent
root=Path('/mnt/md0/jcliu/fow-arena-route')
sys.path.insert(0,str(root/'runs/rc13-castling-leaf-repair-20261130-v1/lane_tools'))
from field import PY,write
from trap_study import acquire,reserved

def run():
    grade=json.loads((p/'decision.json').read_text());zip_path=p/grade['archive']
    if not grade['passed'] or hashlib.sha256(zip_path.read_bytes()).hexdigest()!=grade['sha256']:
        raise ValueError('Package signature mismatch')
    src=(root/'src/zip_check.py').read_text()
    old='os.sched_setaffinity(0,{60,188,61,189})'
    if src.count(old)!=1:raise ValueError('Review new checker affinity')
    (p/'checker-leased.py').write_text(src.replace(old,'assert len(os.sched_getaffinity(0)) == 4'))
    slots=[]
    while not slots:
        slots=acquire(1,[])
        if not slots:time.sleep(20)
    lane,handles=slots[0]
    while set(lane)&reserved():time.sleep(20)
    write(p/'full-check-progress.json',dict(stage='two arena-format games',lane=lane))
    with (p/'zip-check.log').open('x') as log:
        cmd=['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout','--kill-after=15s','45m',
             PY,'-u','-B',p/'checker-leased.py',zip_path]
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,pass_fds=tuple(h.fileno() for h in handles),check=True)
    lines=(p/'zip-check.log').read_text().splitlines()
    format_ok=('archive sha256 '+grade['sha256'] in lines and
               'build.sh exit 0 | files not OK: 0' in lines)
    results=[s for s in lines if s.startswith('candidate as ')]
    if not format_ok or len(results)!=2 or any('failed side None' not in s for s in results):
        raise ValueError(('Arena ZIP check failed',lines))
    write(p/'full-check.json',dict(passed=True,lane=lane,sha256=grade['sha256'],results=results,
          checker=hashlib.sha256(src.encode()).hexdigest(),affinityOnlyAdaptation=True))
if __name__=='__main__':
    try:run()
    except Exception as e:
        write(p/'full-check-error.json',{'error':repr(e)});raise
