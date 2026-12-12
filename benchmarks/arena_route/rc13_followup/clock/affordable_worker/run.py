"""Qualify only native decision mechanics, with no timed games in this runner."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'lane_tools'))
from field import ARENA, LEASES, PY, verify, write
from trap_study import acquire, reserved
from install import install

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def run(slot,args,log):
    lane,locks=slot
    while set(lane)&reserved():time.sleep(30)
    with (HERE/(log+'.log')).open('x') as output:
        subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout',
            '--kill-after=10s','40m',*map(str,args)],cwd=HERE,stdout=output,stderr=subprocess.STDOUT,
            check=True,pass_fds=tuple(f.fileno() for f in locks))

def last(log):
    return json.loads((HERE/(log+'.log')).read_text().splitlines()[-1])

def main():
    if any(k.startswith('FOW_') for k in os.environ):raise ValueError('Unexpected flags')
    with (HERE/'started.json').open('x') as receipt:json.dump(dict(pid=os.getpid(),at=time.time()),receipt)
    for n,digest in json.loads((HERE/'inputs.json').read_text()).items():
        if sha(HERE/n)!=digest:raise ValueError(n)
    stock=ARENA/'release/v11-rc13'; candidate=HERE/'affordable-player'
    verify(stock,json.loads((HERE/'protocol.json').read_text())['package'])
    shutil.copytree(stock,candidate,ignore=shutil.ignore_patterns('__pycache__'))
    install(candidate/'native')
    LEASES.mkdir(exist_ok=True);slot=None
    while slot is None:
        write(HERE/'progress.json',dict(stage='waiting for one lane'))
        free=acquire(1,[])
        if free:slot=free[0]
        else:time.sleep(35)
    write(HERE/'progress.json',dict(stage='compile and parity',lane=slot[0]))
    run(slot,['c++','-O3','-pthread','-std=c++17',candidate/'native/brain.cpp','-o',candidate/'bin/brain'],'build')
    for name,pkg in [('stock',stock),('off',candidate)]:
        run(slot,[PY,'-B',HERE/'parity.py',pkg,HERE/'parity'],'parity-'+name)
    if last('parity-stock')!=last('parity-off'):raise ValueError('Default-off parity failed')
    write(HERE/'build.json',dict(brain=sha(candidate/'bin/brain'),search=sha(candidate/'native/search.hpp'),
         main=sha(candidate/'native/brain.cpp'),parity=last('parity-off')))
    cases=sorted((HERE/'cases').glob('*.json'))
    run(slot,[PY,'-B',HERE/'decision.py',candidate,cases[0],'feedback','affordable'],'feedback')
    referee=json.loads((HERE/'referee-audit.json').read_text())
    data=[]
    for path in cases:
        case=json.loads(path.read_text())
        for bank in [15,80]:
            arms=['stock','affordable']
            if (case['pair']+int(case['color']=='black')+int(bank==80))%2:arms.reverse()
            rec=dict(case=path.stem,bank=bank)
            for arm in arms:
                key=f'{path.stem}-{bank}-{arm}'
                write(HERE/'progress.json',dict(stage='paired decisions',completed=len(data),current=key,lane=slot[0]))
                run(slot,[PY,'-B',HERE/'decision.py',candidate if arm=='affordable' else stock,path,bank,arm],key)
                r=last(key)['rows'][-1]
                if r['choice'] not in referee[path.stem] or not r['strategy'] or r['iterations']<1:
                    raise ValueError(('Unusable decision',key,r))
                rec[arm]={**r,'immediateLoss':referee[path.stem][r['choice']],'trace':sha(HERE/(key+'.log'))}
            b,a=rec['stock'],rec['affordable']
            rec['sameSupportCounts']=all(b[k]==a[k] for k in ['positions','rootWorlds'])
            rec['shortened']=a['affordableRefinement']<min(1.,a['ordinaryRefinement']-1e-7)
            rec['savedWall']=a['searchSeconds']<b['searchSeconds']
            data.append(rec)
            with (HERE/'paired.jsonl').open('a') as f:print(json.dumps(rec,separators=(',',':')),file=f)
    short=[r for r in data if r['shortened']]
    newloss=sum(r['affordable']['immediateLoss'] and not r['stock']['immediateLoss'] for r in data)
    result=dict(paired=len(data),short=len(short),savedWall=sum(r['savedWall'] for r in short),
         additionalImmediateLoss=newloss,agreeCounts=sum(r['sameSupportCounts'] for r in data),
         changedMoves=sum(r['stock']['choice']!=r['affordable']['choice'] for r in data))
    result['passed']=(len(data)==24 and len(short)>=4 and result['savedWall']>=.75*len(short)
                      and result['agreeCounts']==24 and newloss<=1)
    write(HERE/'decision.json',result);write(HERE/'progress.json',dict(stage='complete',**result))

if __name__=='__main__':
    try:main()
    except Exception as error:
        write(HERE/'error.json',dict(error=repr(error)));raise
