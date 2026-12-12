"""Fork identical carried solver states before a single timed private decision on Linux."""
from contextlib import ExitStack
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

from native_patch import patch_candidate, patch_lab

HERE=Path(__file__).resolve().parent
ARENA=Path('/mnt/md0/jcliu/fow-arena-route')
MAIN=Path('/mnt/md0/jcliu/fog-of-war')
STOCK=ARENA/'release/v11-rc13'
BOT=HERE/'lab-rc13'
SETTINGS=dict(FOW_DEEP_DEPTH='6',FOW_DEEP_BOARDS='32',FOW_DEEP_MOVES='4',FOW_DEEP_SECONDS='.6',
              FOW_DEEP_BLEND='.5',FOW_DEEP_GAP='.03',FOW_DEEP_BROAD='-1',FOW_DEEP_TAIL='1',FOW_DEEP_SCAN='0')


def build():
    shutil.copytree(STOCK,BOT,ignore=shutil.ignore_patterns('__pycache__'))
    source=BOT/'native/brain.cpp'
    candidate=patch_candidate(source.read_text())
    (HERE/'candidate-brain.cpp').write_text(candidate)
    source.write_text(patch_lab(candidate,source.parent,(HERE/'snapshot.hpp').read_text()))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',str(source),'-o',str(BOT/'bin/brain')],check=True)
    receipts=[]
    for path in (STOCK,BOT):
        raw=subprocess.check_output([sys.executable,'-B',HERE/'parity.py',path],text=True)
        receipts.append(json.loads(raw.splitlines()[-1]))
    if receipts[0]!=receipts[1]:
        raise ValueError('Default-off release parity failed')
    return dict(parity=receipts[0],labBinary=hashlib.sha256((BOT/'bin/brain').read_bytes()).hexdigest(),
                candidateSource=hashlib.sha256(candidate.encode()).hexdigest())


def run_case(case,fixture):
    sys.path.insert(0,str(MAIN))
    from benchmarks.v6_live_forks import controller
    if (BOT/'player.py').read_bytes()!=Path(controller.player.__file__).read_bytes():
        raise ValueError('Supervisor source drift')
    os.chdir(BOT)
    os.environ.update(runpy.run_path(str(BOT/'launch.py'))['DEFAULTS'])
    os.environ.update(SETTINGS,FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(BOT/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(BOT/'model'),
        OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for variable in ('FOW_POLICY_FILE','FOW_BOOK_FILE'):
        if not Path(os.environ[variable]).is_file():raise FileNotFoundError(os.environ[variable])
    args=SimpleNamespace(brain=str(BOT/'bin/brain'),engine=str(BOT/'bin/stockfish14'),
                         seed=case['seed'],rounds=4 if fixture else 0)
    fields=('choice','positions','empty','iterations','expansions','kingOverride','completeSupportSlice',
            'completeSupportWorlds','completeSupportDone','deepChecked','deepCheckFailed','deepBoards',
            'deepJobs','deepSeconds','deepChosen','deepBest','deepOverride','deepSearchedMove')
    def decide(worker,seq,previous,turn):
        start=time.monotonic()
        bank=turn['bank'];limit=start+bank-min(2.,bank*.25)
        worker.send(controller.player.wire(seq,previous,'-',bank,limit,turn['views']))
        answer=worker.read(limit+1)
        if answer is None or answer.get('seq')!=seq or time.monotonic()>limit+.1:
            raise RuntimeError(('Missing or late decision',case['id'],seq))
        return dict({k:answer[k] for k in fields if k in answer},elapsed=time.monotonic()-start)
    turns=case['turns'][:3] if fixture else case['turns']
    with ExitStack() as scope:
        parent=controller.player.Worker(args,'candidate',case['color'][0])
        scope.callback(parent.close)
        prev='-';agree=0
        for seq,t in enumerate(turns[:-1],1):
            answer=decide(parent,seq,prev,t)
            agree+=answer['choice']==t['move']
            prev=t['move']
        twin,receipt=controller.copy_worker(parent)
        scope.callback(twin.close)
        twin.send(b'LABVERIFY\n')
        if twin.read(time.monotonic()+5)!={'armed':True}:raise ValueError('Verifier was not armed')
        order=['stock','verify']
        if hashlib.sha256(case['id'].encode()).digest()[0]%2:order.reverse()
        arms={}
        for arm in order:
            arms[arm]=decide(parent if arm=='stock' else twin,len(turns),prev,turns[-1])
        if fixture and any(arms['stock'].get(k)!=arms['verify'].get(k) for k in ('choice','positions','iterations','expansions')):
            raise ValueError('Same-work twin diverged on default-off fixture')
        if arms['verify'].get('deepOverride') and not arms['verify'].get('completeSupportDone'):
            raise ValueError('Incomplete verification changed a decision')
        return dict(id=case['id'],turn=len(turns),prefixAgreement=agree,order=order,arms=arms,
                    forkSignature=hashlib.sha256(receipt['signature'].encode()).hexdigest())


if __name__=='__main__':
    if not runpy.run_path(str(STOCK/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise RuntimeError('Release memory policy unavailable')
    value=build() if sys.argv[1]=='build' else run_case(json.loads(Path(sys.argv[1]).read_text()),len(sys.argv)>3)
    with Path(sys.argv[2]).open('x') as dest:json.dump(value,dest,allow_nan=False)
