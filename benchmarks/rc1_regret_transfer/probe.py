"""Replay the same private prefix through pristine, disabled and switched RC1 brains."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_regret_transfer.build import build
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.paper_clock.study import save, sha

SIDES = ('white','black')
WORK = ('positions','rootWorlds','freshWorlds','carriedWorlds','offPathWorlds','strategy','choice','iterations','expansions')


def read(path):
    return json.loads(path.read_text())


def select(plan, parent):
    selected = []
    for panel, directory in plan['panels'].items():
        pool = []
        for d in sorted((ROOT/directory).glob('reserve-*/')):
            spec = read(d/'spec.json')
            commands = read(d/'receipt.json')['commands']
            seats = [i for i,c in enumerate(commands) if '--brain' in c and c[c.index('--brain')+1].endswith('/'+parent+'/brain')]
            assert len(seats)==1
            seat=seats[0]
            with gzip.open(d/(SIDES[seat]+'.jsonl.gz'),'rt') as f:
                for turn,line in enumerate(f,1):
                    if turn>16: break
                    t=json.loads(line)
                    if t['decisionSource']!='search' or t['overflowUpdates'] or t['positions']>8192: break
                    if turn>=7 and t['carriedWorlds']>=12:
                        key=sha256(f"{panel}/{d.name}/{turn}/regret-transfer".encode()).hexdigest()
                        cmd=commands[seat]
                        pool.append((key,dict(panel=panel,game=str(d.relative_to(ROOT)),seat=seat,turn=turn,
                            family=spec['seed'],seed=int(cmd[cmd.index('--seed')+1]))))
        families=set()
        for _,case in sorted(pool):
            if case['family'] in families: continue
            selected.append(case); families.add(case['family'])
            if len(families)==10: break
        assert len(families)==10
    return selected


def measure(out,plan,case):
    side=SIDES[case['seat']]
    with gzip.open(ROOT/case['game']/'replay.json.gz','rt') as f:frames=json.load(f)['frames']
    def run(exe,start):
        env=dict(os.environ,FOGITOS_REBASE_FROM_TURN=str(start))
        prefix=[]
        for turn in range(1,case['turn']+1):
            ply=2*(turn-1)+case['seat']
            first=0 if turn==1 else ply-1
            actual='-' if turn==1 else frames[ply-1]['move']
            prefix.append(wire(turn,actual,'-',1200.,time.monotonic()+600.,[frames[i][side] for i in range(first,ply+1)]))
        res=subprocess.run([exe,'candidate',side[0],str(case['seed']),ROOT/plan['engine'],'24'],
            env=env,input=b''.join(prefix),capture_output=True,check=True,timeout=600)
        lines=res.stdout.splitlines()
        assert lines[0]==b'READY' and len(lines)==case['turn']+1
        return [json.loads(x) for x in lines[1:]]
    ref=run(out/'pristine',0);off=run(out/'brain',0);on=run(out/'brain',case['turn'])
    for i,(a,b,c) in enumerate(zip(ref,off,on),1):
        assert all(a[k]==b[k] for k in WORK) and 'rebasedInfos' not in b
        if i<case['turn']: assert all(a[k]==c[k] for k in WORK) and 'rebasedInfos' not in c
    base,changed=ref[-1],on[-1]
    assert all(base[k]==changed[k] for k in WORK[:5])
    s,t=base['strategy'],changed['strategy']
    tv=sum(abs(s.get(a,0)-t.get(a,0)) for a in set(s)|set(t))/2
    return dict(**case,base={k:base[k] for k in WORK},changed={k:changed[k] for k in WORK},
        rebased=changed['rebasedInfos'],mass=changed['rebasedRegretMass'],tv=tv)


def main(path, resume):
    plan=read(path);out=ROOT/'results'/plan['id']
    parent=ROOT/plan['parent']
    selection=select(plan,plan['parent'])
    if resume:
        assert read(out/'protocol.json')==plan and read(out/'selection.json')==selection
        assert not (out/'cases').exists() and not (out/'summary.json').exists()
        assert sha(out/'brain')==read(out/'build.json')['binary']
    else:
        out.mkdir(exist_ok=False)
        shutil.copyfile(path,out/'protocol.json')
        save(out/'selection.json',selection)
        build(parent,out)
        subprocess.run(['c++','-O3','-std=c++17','-pthread',parent/'sources/brain.cpp','-o',out/'pristine'],check=True)
    (out/'cases').mkdir()
    by_panel=defaultdict(list);rows=[]
    with ThreadPoolExecutor(max_workers=3) as workers:
        for r in workers.map(lambda c:measure(out,plan,c),selection):
            by_panel[r['panel']].append(r);rows.append(r)
            save(out/'cases'/(r['panel']+'-'+str(r['family'])+'.json'),r)
    summary={panel:dict(cases=len(rs),active=sum(r['mass']>0 for r in rs),
        distributionsChanged=sum(r['tv']>.01 for r in rs),movesChanged=sum(r['base']['choice']!=r['changed']['choice'] for r in rs),
        largestTV=max(r['tv'] for r in rs)) for panel,rs in by_panel.items()}
    sources=[Path(__file__).resolve(),Path(__file__).with_name('build.py').resolve(),path,ROOT/plan['engine']]
    save(out/'summary.json',dict(panels=summary,
        advance=sum(r['mass']>0 for r in rows)>=5 and any(r['tv']>.01 for r in rows),
        hashes={str(p.relative_to(ROOT)):sha(p) for p in sources},pristine=sha(out/'pristine'),candidate=sha(out/'brain')))
    print((out/'summary.json').read_text())


if __name__=='__main__':main(Path(sys.argv[1]).resolve(), '--resume-after-output-error' in sys.argv[2:])
