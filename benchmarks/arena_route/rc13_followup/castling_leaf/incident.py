"""Run once on the archived private transcript of the T2 castling forfeit."""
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

def play(pkg):
    case=json.loads((HERE/'private.json').read_text())
    sys.path.insert(0,str(pkg));os.chdir(pkg)
    import player
    os.environ.update(runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'])
    os.environ.update(FOW_STREAMED_SEARCH='0',FOW_TACTICAL32='tactical',FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(pkg/'model'),
        FOW_CASTLE_NO_PV='1',FOW_SEARCH_CAP_EARLY='3.5',FOW_SEARCH_EARLY_TURNS='10',FOW_SEARCH_CAP='6',
        FOW_CLOCK_SHARE='12',FOW_CLOCK_RESERVE='30',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    if not runpy.run_path(str(pkg/'thp_policy.py'))['configure'](allow_unsupported=False)['disabled']:
        raise ValueError('THP policy failed')
    worker=player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'),engine=str(pkg/'bin/stockfish14'),
                         seed=case['seed'],rounds=0),'candidate','b')
    try:
        for i,t in enumerate(case['turns'],1):
            end=time.monotonic()+t['bank']-min(2.,t['bank']*.25)
            worker.send(player.wire(i,'-',t['own'],t['bank'],end,t['views']));r=worker.read(end)
            if not r or r['empty'] or r['seq']!=i or (t['own']!='-' and r['choice']!=t['own']):
                raise ValueError(('Incomplete transcript',i))
            print(json.dumps(dict(turn=i, **{k:r.get(k) for k in ('choice','positions','rootWorlds','iterations',
                'incidentWhiteKingside','incidentWhiteQueenside','incidentBlackRights','castlingEvalFallbacks',
                'castlingTerminalLeafScores','engineFailures')})),flush=True)
    finally:worker.close()

def main():
    sys.path.insert(0,str(HERE/'lane_tools'))
    from field import ARENA,LEASES,PY,write
    from trap_study import acquire,reserved
    with (HERE/'started.json').open('x') as f:json.dump(dict(pid=os.getpid(),at=time.time()),f)
    for n,h in json.loads((HERE/'inputs.json').read_text()).items():
        if hashlib.sha256((HERE/n).read_bytes()).hexdigest()!=h:raise ValueError(n)
    prior=ARENA/'runs/rc13-castling-leaf-repair-20261130-v1'
    receipt=json.loads((prior/'decision.json').read_text())
    if not receipt['passed'] or receipt['brain']!='c4a76374819dd99f67f40c4821482b02758be971b6ee3f4a16b7c2330e8e25ac':
        raise ValueError('Required parent fixture missing')
    pkg=HERE/'instrumented'
    shutil.copytree(prior/'repaired',pkg,ignore=shutil.ignore_patterns('__pycache__'))
    if hashlib.sha256((pkg/'native/runtime.hpp').read_bytes()).hexdigest()!=receipt['runtime']:raise ValueError('Changed leaf evaluator')
    source=pkg/'native/brain.cpp';text=source.read_text()
    tag='                m.set("beliefSeconds",elapsed);'
    if text.count(tag)!=1:raise ValueError('Unexpected metric point')
    source.write_text(text.replace(tag,'''                if(seq==35){
                    size_t king=0,queen=0,black=0;
                    for(const auto& s:bot->belief.states){
                        king+=bool(s.rights&bit(7));queen+=bool(s.rights&bit(0));black+=bool(s.rights&(U(255)<<56));
                    }
                    m.set("incidentWhiteKingside",king);m.set("incidentWhiteQueenside",queen);m.set("incidentBlackRights",black);
                }
'''+tag))
    LEASES.mkdir(exist_ok=True)
    while True:
        write(HERE/'progress.json',dict(stage='waiting for lane'))
        slots=acquire(1,[])
        if slots:break
        time.sleep(35)
    lane,handles=slots[0]
    for label,args in [('compile',['c++','-O3','-std=c++17','-pthread',pkg/'native/brain.cpp','-o',pkg/'bin/brain']),
                       ('transcript',[PY,'-B',HERE/'incident.py','play',pkg])]:
        while reserved()&set(lane):time.sleep(30)
        write(HERE/'progress.json',dict(stage=label,lane=lane))
        with (HERE/(label+'.log')).open('x') as f:
            subprocess.run(['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout',
                '--kill-after=10s','30m',*map(str,args)],cwd=HERE,stdout=f,stderr=subprocess.STDOUT,check=True,
                pass_fds=tuple(h.fileno() for h in handles))
    rows=[json.loads(l) for l in (HERE/'transcript.log').read_text().splitlines() if l.startswith('{"turn"')]
    if len(rows)!=35 or rows[-1]['choice'] not in json.loads((HERE/'legal-audit.json').read_text()):
        raise ValueError('Failed full transcript or referee legality')
    write(HERE/'decision.json',dict(final=rows[-1],turns=len(rows),reconstructed=True))
    write(HERE/'progress.json',dict(stage='complete'))

if __name__=='__main__':
    if len(sys.argv)>1:play(Path(sys.argv[2]))
    else:
        try:main()
        except Exception as e:
            (HERE/'error.json').write_text(json.dumps(dict(error=repr(e))));raise
