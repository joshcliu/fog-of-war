"""Fit and test an attacker's forecast of what the opposing belief contains."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import random
import shutil
from statistics import fmean
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock.study import save, sha

HERE=Path(__file__).parent
SIDES=('white','black')


def read(path):
    return json.loads(path.read_text())


def select(p):
    games=[]
    for panel,folder in p['panels'].items():
        dirs=sorted((ROOT/folder/'match').glob('reserve-*/spec.json'))
        assert len(dirs)==50
        for f in dirs:
            d=f.parent
            spec=read(f)
            cmds=read(d/'receipt.json')['commands']
            seats=[i for i,cmd in enumerate(cmds) if '--brain' in cmd and cmd[cmd.index('--brain')+1].endswith('/'+p['parent']+'/brain')]
            assert len(seats)==1
            games.append(dict(panel=panel,seed=spec['seed'],game=d.name,dir=str(d.relative_to(ROOT)),attacker=SIDES[seats[0]]))
    assert len({(g['panel'],g['seed'],g['attacker']) for g in games})==150
    return games


def extract(g,p,out,role):
    d=ROOT/g['dir']
    side=g['attacker'] if role=='predict' else SIDES[1-SIDES.index(g['attacker'])]
    seat=SIDES.index(side)
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:trace=list(map(json.loads,f))
    instructions=[]
    for ply,frame in enumerate(frames[:-1]):
        if ply>60:break
        instructions.append('obs '+frame[side])
        if ply%2!=seat:continue
        turn=ply//2
        if turn>=len(trace):break
        r=trace[turn]
        if r.get('decisionSource')!='search' or r['overflowUpdates'] or r['positions']>65536:break
        assert r['move']==frames[ply+1]['move']
        instructions.append('count '+str(r['positions']))
        if role=='predict' and ply>=6:
            salt=hashlib.sha256(f"{p['id']}/{g['panel']}/{g['game']}/{ply}".encode()).hexdigest()[:16]
            instructions.append(f"predict {ply} {int(salt,16)} {p['worlds']} {r['move']}")
        elif role=='label' and ply>=7:instructions.append(f'label {ply-1}')
        instructions.append('move '+r['move'])
    run=subprocess.run([out/'probe',role,side],input='\n'.join(instructions)+'\n',text=True,capture_output=True,check=True)
    rows=[]
    for line in run.stdout.splitlines():
        v=line.split();record=dict(panel=g['panel'],seed=g['seed'],game=g['game'],ply=int(v[0]))
        if role=='predict':record.update(worlds=int(v[1]),direct=float(v[2]),same=float(v[3]),hidden=float(v[4]))
        else:record.update(threats=int(v[1]),boards=int(v[2]))
        rows.append(record)
    return rows


def features(r,extended):
    cols=[1.,r['direct'],r['same'],r['same']*r['direct']]
    if extended:cols.append(r['hidden'])
    return cols


def fit(rows,extended):
    seeds=defaultdict(list)
    for r in rows:seeds[r['seed']].append(r)
    x=np.array([features(r,extended) for r in rows])
    y=np.array([r['target'] for r in rows])
    weights=np.array([1./(len(seeds)*len(seeds[r['seed']])) for r in rows])
    penalty=np.eye(x.shape[1])*.001;penalty[0,0]=0.
    return np.linalg.solve(x.T@(weights[:,None]*x)+penalty,x.T@(y*weights))


def summarize(rows,coefs):
    families=defaultdict(list)
    for r in rows:
        raw=[r['direct'],r['hidden']]
        fitted=[float(np.clip(np.dot(c,features(r,extended)),0,1)) for extended,c in enumerate(coefs)]
        r['baseline'],r['enhanced']=fitted
        families[r['seed']].append([(v-r['target'])**2 for v in raw+fitted])
    per=[np.mean(v,axis=0) for v in families.values()]
    diff=[float(v[3]-v[2]) for v in per]
    rng=random.Random(9949203)
    boot=sorted(fmean(rng.choices(diff,k=len(diff))) for _ in range(4000))
    mse=dict(zip(('direct','hidden','baseline','enhanced'),map(float,np.mean(per,axis=0))))
    return dict(families=len(per),turns=len(rows),strictlyUncertain=sum(0<r['target']<1 for r in rows),mse=mse,
                paired95=[boot[99],boot[3899]],averageDifference=fmean(diff))


def main(path):
    p=read(path)
    out=ROOT/'results'/p['id'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    source=ROOT/p['parent']/'sources/belief.cpp'
    assert sha(source)==read(source.parent.parent/'build.json')['sources'][source.name]
    subprocess.run(['c++','-O3','-std=c++17','-I',source.parent,HERE/'probe.cpp','-o',out/'probe'],check=True)
    games=select(p)
    save(out/'selection.json',games)
    for role in ('predict','label'):
        output=out/(role+'.jsonl')
        with ThreadPoolExecutor(max_workers=4) as pool, output.open('x') as dest:
            for group in pool.map(lambda g:extract(g,p,out,role),games):
                for r in group:print(json.dumps(r,separators=(',',':')),file=dest)
        if role=='predict':save(out/'seal.json',dict(predictions=sha(output),source=sha(source),probe=sha(out/'probe'),plan=sha(path)))
    assert sha(out/'predict.jsonl')==read(out/'seal.json')['predictions']
    def key(r):return (r['panel'],r['game'],r['ply'])
    labels={key(r):r for r in map(json.loads,(out/'label.jsonl').read_text().splitlines())}
    rows=defaultdict(list)
    total=defaultdict(int)
    for r in map(json.loads,(out/'predict.jsonl').read_text().splitlines()):
        total[r['panel']]+=1
        target=labels.get(key(r))
        if not r['worlds'] or target is None:continue
        r.update(target=target['threats']/target['boards'],targetBoards=target['boards'])
        rows[r['panel']].append(r)
    coefs=[fit(rows['development'],v) for v in (False,True)]
    panels={k:dict(predictions=total[k],**summarize(rows[k],coefs)) for k in p['panels']}
    passed=all(r['families']>=15 and r['strictlyUncertain']>=30 and r['mse']['hidden']<r['mse']['direct']
               and r['paired95'][1]<0 for k,r in panels.items() if k!='development')
    save(out/'joined.json',dict(rows))
    save(out/'summary.json',dict(panels=panels,coefficients=[c.tolist() for c in coefs],gate=passed,
                                 inputHashes={f.name:sha(f) for f in (path,HERE/'probe.cpp',Path(__file__),out/'predict.jsonl',out/'label.jsonl')}))
    print(json.dumps(panels))


if __name__=='__main__':main(Path(sys.argv[1]))
