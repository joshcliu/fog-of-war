"""Run the fresh private decision study on its isolated CPU lease."""
import hashlib
import json
import math
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from install import install
from probe import probe

HERE=Path(__file__).resolve().parent
RUNS=HERE.parent
PARENT=RUNS.parent/'release/v11-rc12c'
PURE=HERE/'candidate'
PKG=HERE/'probe'
OLD=RUNS/'rc18-carry-selection-audit-20261201-v1'
ARCHIVE=RUNS/'rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19'
sys.path.insert(0,str(OLD))
from enroll import private_turns

def save(p,data):
    with p.open('x') as f:json.dump(data,f,indent=2)

def enroll():
    old={c['pair'] for c in json.loads((OLD/'enrollment.json').read_text())['cases']}
    pairs=set(old);answer=[];randomizer=random.Random(40242026)
    for color in ('white','black'):
        pool=[]
        for f in sorted((ARCHIVE/'metrics').glob('stock-*-'+color+'.candidate.jsonl')):
            pair=int(f.name.split('-')[1])
            if pair in pairs:continue
            choices=[];last=None
            for x in map(json.loads,f.read_text().splitlines()):
                if last and 13<=x['decision']<=38 and last.get('decisionSource')=='search' and x.get('decisionSource')=='search' and x.get('droppedOnPath',0)>0:
                    choices.append((x['decision'],x['droppedOnPath']))
                last=x
            if choices:pool.append((pair,f.name.split('.')[0],choices))
        randomizer.shuffle(pool)
        for pair,name,choices in pool[:8]:
            seq,drop=randomizer.choice(choices)
            answer.append(dict(pair=pair,color=color,id=name,seq=seq,originalDrop=drop));pairs.add(pair)
    if len(pairs)-len(old)!=16:raise RuntimeError('enrollment failed')
    return answer

def run_case(case):
    sys.path.insert(0,str(PKG));import player
    os.chdir(PKG)
    os.environ.update(runpy.run_path(str(PKG/'launch.py'))['DEFAULTS'])
    shadow=HERE/(case['id']+'.child.json')
    if shadow.exists():raise ValueError('refusing duplicate shadow')
    os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
                      FOW_PRIOR_SCRIPT=str(PKG/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_MODEL=str(PKG/'model'),FOW_MASS_SHADOW_TURN=str(case['seq']),
                      FOW_MASS_SHADOW_FILE=str(shadow),FOW_CONSERVE_SURVIVOR_MASS='0',
                      OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    if not runpy.run_path(str(PKG/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise ValueError('THP failed')
    args=SimpleNamespace(brain=str(PKG/'bin/brain'),engine=str(PKG/'bin/stockfish14'),
                         seed=4177000000+case['pair'],rounds=128)
    worker=player.Worker(args,'candidate',case['color'][0])
    prev={}
    try:
        for seq,t in enumerate(private_turns(ARCHIVE,case),1):
            target=seq==case['seq']
            limit=time.monotonic()+(180. if target else t['bank']-min(2.,t['bank']/4))
            worker.send(player.wire(seq,'-','-' if target else t['move'],t['bank'],limit,t['views']))
            m=worker.read(limit)
            if not m or m.get('seq')!=seq or not target and m.get('choice')!=t['move']:
                raise ValueError('unverified replay')
            if not target:prev=m
    finally:worker.close()
    if not shadow.exists():
        if m.get('empty') and m.get('choice')=='-':
            return dict(**case,unsupported='Both branches shared the same empty predecision state')
        raise ValueError(('expected mass comparison missing',m.get('choice'),m.get('positions')))
    alt=json.loads(shadow.read_text())
    if (alt['massSignature'],alt['seq'])!=(m['massSignature'],seq):raise ValueError('roster mismatch')
    count=len(m['massPrior'])
    if count!=len(alt['massPrior']) or count!=len(m['massExpected']) or not count:
        raise ValueError('groups disagree')
    diff=max(abs(a-b) for a,b in zip(m['massExpected'],alt['massPrior']))
    if diff>1e-9:raise ValueError(('real versus counterfactual group prior',diff))
    support=m['massLegal'].keys()
    if set(support)!=set(alt['massLegal']) or m['choice'] not in support or alt['choice'] not in support:
        raise ValueError('invalid action support')
    if m['iterations']!=alt['iterations'] or m['iterations']!=138:raise ValueError('incomplete fixed solver')
    tv=.5*sum(abs(a-b) for a,b in zip(m['massPrior'],alt['massPrior']))
    strategy_tv=.5*sum(abs(m['strategy'].get(k,0.)-alt['strategy'].get(k,0.)) for k in support)
    if tv<1e-10 and (m['choice']!=alt['choice'] or strategy_tv>1e-8):
        raise ValueError('non-prior difference at zero prior effect')
    keep=('choice','massSignature','massPrior','massExpected','iterations','expansions','droppedOnPath','positions','strategy','kingOverride','kingSearchedMove')
    return dict(**case,priorMoveExpansions=prev.get('expansions'),comparedGroups=count,matchError=diff,priorTV=tv,strategyTV=strategy_tv,
                changed=m['choice']!=alt['choice'],stock={k:m[k] for k in keep if k in m},
                candidate={k:alt[k] for k in keep if k in alt})

def main():
    if HERE.name!=json.loads((HERE/'protocol.json').read_text())['id']:raise ValueError('study name')
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    sys.path.insert(0,str(RUNS/'rc13-clock-validation-20261130-v1/capacity'))
    from capacity import available
    from field import PY,verify
    verify(PARENT,'e52e9c333c926f580224cb5f3aeebc6c40a16fb3120261575af5eca85b5497ad')
    slots=[]
    while not slots:
        slots=available(1,[])
        if not slots:time.sleep(10)
    lane,handles=slots[0];os.sched_setaffinity(0,lane)
    save(HERE/'start.json',dict(pid=os.getpid(),lane=lane))
    def run(*cmd):
        return subprocess.check_output(['prlimit','--as=8589934592','--','timeout','10m',*map(str,cmd)],cwd=HERE,text=True)
    cases=enroll();save(HERE/'enrollment.json',cases)
    shutil.copytree(PARENT,PURE,ignore=shutil.ignore_patterns('__pycache__'))
    install(PURE);shutil.copytree(PURE,PKG)
    probe(PKG)
    for pkg in [PURE,PKG]:run('c++','-std=c++17','-pthread','-O3',pkg/'native/brain.cpp','-o',pkg/'bin/brain')
    run('c++','-O2','-std=c++17',HERE/'fixture.cpp','-o',HERE/'fixture')
    previous=RUNS/'rc18-carry-mass-audit-20261201-v1'
    old_fixture=run(previous/'fixture').strip()
    save(HERE/'fixture.json',dict(production=run(HERE/'fixture').strip(),massMath=old_fixture))
    parity=RUNS/'rc13-castling-leaf-repair-20261130-v1'
    std=json.loads(run(PY,'-B',parity/'parity.py',PARENT,parity/'parity'))
    for pkg in (PURE,PKG):
        if json.loads(run(PY,'-B',parity/'parity.py',pkg,parity/'parity'))!=std:raise ValueError('feature-off parity')
    save(HERE/'parity.json',std)
    for case in cases:save(HERE/(case['id']+'.json'),json.loads(run(PY,'-B',HERE/'run.py',case['id'])))
    save(HERE/'complete.json',dict(cases=len(cases),sha256={p.name:hashlib.sha256((p/'bin/brain').read_bytes()).hexdigest() for p in (PURE,PKG)}))
    for h in handles:h.close()
if __name__=='__main__':
    if len(sys.argv)>1:
        case=next(c for c in json.loads((HERE/'enrollment.json').read_text()) if c['id']==sys.argv[1])
        print(json.dumps(run_case(case)))
    else:
        try: main()
        except Exception as e:
            save(HERE/'error.json',dict(message=repr(e)));raise
