"""Read a policy forecast after the last ordinary search of one archived private transcript."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ARENA=Path('/mnt/md0/jcliu/fow-arena-route')
PARENT=ARENA/'release/v11-rc13'
BOT=HERE/'metered-rc13'


def modify(source, header):
    text=source.read_text()
    at='            size_t seq,count;double bank,deadline;'
    if text.count(at)!=1 or text.count('using namespace obscuro;')!=1:
        raise ValueError('Unexpected RC13 native source')
    shutil.copy2(header,source.parent/header.name)
    text=text.replace('using namespace obscuro;','#include "forecast.hpp"\nusing namespace obscuro;')
    text=text.replace(at,'''            if(line.rfind("LABREPLY ",0)==0){
                if(!bot || empty || !bot->search || !bot->search->actual) std::cout<<"{}"<<std::endl;
                else std::cout<<rc13_reply::read(*bot,line.substr(9),move_table).json()<<std::endl;
                continue;
            }
'''+at)
    source.write_text(text)


def build():
    shutil.copytree(PARENT,BOT,ignore=shutil.ignore_patterns('__pycache__'))
    modify(BOT/'native/brain.cpp',HERE/'forecast.hpp')
    subprocess.run(['c++','-O3','-std=c++17','-pthread','native/brain.cpp','-o','bin/brain'],cwd=BOT,check=True)
    parity=[]
    for p in (PARENT,BOT):
        raw=subprocess.check_output([sys.executable,'-B',str(HERE/'parity.py'),str(p)],text=True)
        parity.append(json.loads(raw.splitlines()[-1]))
    if parity[0]!=parity[1]:
        raise ValueError('Release parity failed')
    return dict(parity=parity[0],brain=hashlib.sha256((BOT/'bin/brain').read_bytes()).hexdigest())


def forecast(case, fixture=False):
    if not case['turns']:return dict(id=case['id'],status='game ended before landmark reply')
    sys.path.insert(0,str(BOT))
    import player
    defaults=runpy.run_path(str(BOT/'launch.py'))['DEFAULTS']
    os.environ.update(defaults,FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(BOT/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(BOT/'model'),
        OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    args=SimpleNamespace(brain=str(BOT/'bin/brain'),engine=str(BOT/'bin/stockfish14'),seed=case['seed'],rounds=4 if fixture else 0)
    worker=player.Worker(args,'candidate',case['color'][0])
    last='-'
    agreement=searched=0
    try:
        turns=case['turns'][:2] if fixture else case['turns']
        for seq,turn in enumerate(turns,1):
            started=time.monotonic()
            bank=turn['bank']
            end=started+max(.01,bank-min(2.,bank*.25))
            worker.send(player.wire(seq,last,'-',bank,end,turn['views']))
            result=worker.read(end+2.)
            if result is None or result.get('seq')!=seq or time.monotonic()>end+0.1:
                raise RuntimeError(('Incomplete or late archived turn',case['id'],seq))
            agreement+=result['choice']==turn['move']
            searched+=result['choice']!='-'
            last=turn['move']
        audit=dict(id=case['id'],searchTurns=searched,matchTurns=agreement,turns=len(turns),
                   reconstructedTarget=result['choice'],conditionedOn=last)
        if result['choice']=='-':return dict(**audit,status='no ordinary search at target')
        worker.send(('LABREPLY '+last+'\n').encode())
        pred=worker.read(time.monotonic()+60)
        if pred is None:raise RuntimeError('Missing forecast')
        if not pred.get('native'):return dict(**audit,status='no positive prior')
        for label in ('native','uniform','table','reach'):
            if label=='reach' and not pred.get('reach'):continue
            if any(v<0 or v>1.000001 for v in pred[label].values()) or abs(sum(pred[label].values())-1.)>1e-5:
                raise ValueError(('Invalid probabilities',case['id'],label))
        if fixture:
            worker.send(('LABREPLY '+last+'\n').encode())
            if pred!=worker.read(time.monotonic()+60):raise ValueError('Readout changed on second query')
        return dict(**audit,status='sealed',forecast=pred)
    finally:
        worker.close()


if __name__=='__main__':
    policy=runpy.run_path(str(PARENT/'thp_policy.py'))['configure'](allow_unsupported=False)
    if not policy['disabled']:raise RuntimeError('Unverified Linux memory policy')
    if sys.argv[1]=='build':
        out=build()
    else:
        case=json.loads(Path(sys.argv[1]).read_text())
        out=forecast(case,fixture=len(sys.argv)>3)
    with Path(sys.argv[2]).open('x') as f:json.dump(out,f,allow_nan=False)
