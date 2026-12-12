"""Build a probe in an isolated directory and replay private trajectories on a leased lane."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from enroll import enroll, private_turns
from install import install

HERE=Path(__file__).resolve().parent
RUNS=HERE.parent
PARENT=RUNS.parent/'release/v11-rc12c'
PKG=HERE/'instrumented'
ARCHIVE=RUNS/'rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19'
SHA='e52e9c333c926f580224cb5f3aeebc6c40a16fb3120261575af5eca85b5497ad'


def save(path,value):
    with path.open('x') as f:json.dump(value,f,indent=2)


def replay(case):
    sys.path.insert(0,str(PKG))
    import player
    os.chdir(PKG)
    os.environ.update(runpy.run_path(str(PKG/'launch.py'))['DEFAULTS'])
    os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(PKG/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_MODEL=str(PKG/'model'),FOW_CARRY_AUDIT_PREP_TURN=str(case['seq']-1),
                      OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    if not runpy.run_path(str(PKG/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise ValueError('Huge page policy failed')
    args=SimpleNamespace(brain=str(PKG/'bin/brain'),engine=str(PKG/'bin/stockfish14'),
                         seed=4124000001+case['pair'],rounds=4)
    turns=private_turns(ARCHIVE,case)
    ans=[]
    worker=player.Worker(args,'candidate',case['color'][0])
    try:
        for seq,t in enumerate(turns,1):
            deadline=time.monotonic()+t['bank']-min(2.,t['bank']/4)
            worker.send(player.wire(seq,'-',t['move'],t['bank'],deadline,t['views']))
            m=worker.read(deadline)
            if not m or (m.get('seq'),m.get('choice'))!=(seq,t['move']):
                raise ValueError(('unverified private replay',case['id'],seq))
            ans.append({k:v for k,v in m.items() if k.startswith('audit') or k in
                        ('seq','droppedOnPath','freshWorlds','carriedWorlds','iterations','expansions','positions','empty')})
    finally:worker.close()
    if any(m.get('auditPrepared') for m in ans[:-2]) or ans[-1].get('auditPrepared'):
        raise ValueError('prepared a wrong decision')
    return dict(**case,turns=ans)


def main():
    p=json.loads((HERE/'protocol.json').read_text())
    if HERE.name!=p['id']:raise ValueError('study identity')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    sys.path.insert(0,str(RUNS/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available
    from field import PY, verify
    verify(PARENT,SHA)
    slots=[]
    while not slots:
        slots=available(1,[])
        if not slots:time.sleep(10)
    lane,handles=slots[0];os.sched_setaffinity(0,lane)
    save(HERE/'start.json',dict(pid=os.getpid(),lane=lane))
    enrollment=json.loads((RUNS/'rc18-carry-selection-audit-20261201-v1/enrollment.json').read_text())
    digest=hashlib.sha256(json.dumps(enrollment,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest!='448f6a2fac91bd61cf8f0178813668e0ecb23c6441a9be121a7c9c18fb9f2ed6':raise ValueError('enrollment changed')
    save(HERE/'enrollment.json',enrollment)
    shutil.copytree(PARENT,PKG,ignore=shutil.ignore_patterns('__pycache__'))
    install(PKG)
    def run(*cmd):
        return subprocess.check_output(['prlimit','--as=8589934592','--','timeout','10m',*map(str,cmd)],cwd=HERE,text=True)
    run('c++','-O2','-std=c++17',HERE/'fixture.cpp','-o',HERE/'fixture')
    save(HERE/'fixture.json',dict(output=run(HERE/'fixture').strip()))
    run('c++','-std=c++17','-pthread','-O3',PKG/'native/brain.cpp','-o',PKG/'bin/brain')
    parity=RUNS/'rc13-castling-leaf-repair-20261130-v1'
    baseline=json.loads(run(PY,'-B',parity/'parity.py',PARENT,parity/'parity'))
    if json.loads(run(PY,'-B',parity/'parity.py',PKG,parity/'parity'))!=baseline:raise ValueError('stock parity failed')
    save(HERE/'parity.json',baseline)
    for c in enrollment['cases']:
        save(HERE/(c['id']+'.json'),json.loads(run(PY,'-B',HERE/'run.py',c['id'])))
    save(HERE/'complete.json',dict(cases=len(enrollment['cases']),worker=hashlib.sha256((PKG/'bin/brain').read_bytes()).hexdigest()))
    for h in handles:h.close()


if __name__=='__main__':
    if len(sys.argv)>1:
        cases=json.loads((HERE/'enrollment.json').read_text())['cases']
        c=next(c for c in cases if c['id']==sys.argv[1])
        print(json.dumps(replay(c)))
    else:
        try:main()
        except Exception as exc:
            save(HERE/'error.json',dict(error=repr(exc)))
            raise
