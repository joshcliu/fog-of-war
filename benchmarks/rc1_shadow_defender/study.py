"""Predict an opponent's uncertainty by replaying only simulated defender histories."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import shutil
from statistics import fmean
import subprocess
import sys

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.rc1_defender_belief.study import SIDES,read,save,sha

HERE=Path(__file__).resolve().parent


def select(p):
    games=[]
    root=p['parent']+'/brain'
    for panel,folder in p['panels'].items():
        dirs=sorted((ROOT/folder/'match').glob('*/spec.json' if panel=='submitted' else 'reserve-*/spec.json'))
        assert len(dirs)==50
        for f in dirs:
            d=f.parent;spec=read(f)
            seats=[i for i,cmd in enumerate(read(d/'receipt.json')['commands']) if '--brain' in cmd and cmd[cmd.index('--brain')+1].endswith('/'+root)]
            assert len(seats)==1
            seat=seats[0];side=SIDES[seat]
            trace=list(map(json.loads,gzip.open(d/(side+'.jsonl.gz'),'rt')))
            possible=[]
            for i,r in enumerate(trace):
                if r['decisionSource']!='search' or r['overflowUpdates'] or r['positions']>8192:break
                ply=2*i+seat
                if 6<=ply<=48:
                    key=sha256(f'shadow-history/{panel}/{d.name}/{ply}'.encode()).hexdigest()
                    possible.append((key,ply))
            chosen=sorted(ply for _,ply in sorted(possible)[:6])
            games.append(dict(panel=panel,seed=spec['seed'],game=d.name,dir=str(d.relative_to(ROOT)),attacker=side,plies=chosen))
    return games


def attacker(g,p,out):
    if not g['plies']:return [],[]
    d=ROOT/g['dir'];side=g['attacker'];seat=SIDES.index(side)
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    trace=list(map(json.loads,gzip.open(d/(side+'.jsonl.gz'),'rt')))
    maxply=min(max(g['plies']),len(frames)-2)
    ops=['start '+frames[0][side]]
    key=sha256(f"{p['id']}/{g['panel']}/{g['game']}".encode()).hexdigest()[:16]
    for ply in range(maxply+1):
        if ply:
            move=frames[ply]['move'] if (ply-1)%2==seat else '-'
            ops.append('step '+move+' '+frames[ply][side])
        if ply%2!=seat:continue
        r=trace[ply//2];ops.append('count '+str(r['positions']))
        if ply in g['plies']:
            action=frames[ply+1]['move']
            assert r['move']==action
            ops.append(f"predict {ply} {int(key,16)^ply} {p['worlds']} {action}")
    run=subprocess.run([out/'probe',side,str(int(key,16))],input='\n'.join(ops)+'\n',capture_output=True,text=True)
    if run.returncode:raise RuntimeError(f"{g['game']} {run.stderr}")
    records=[]; witnesses=[]
    for line in run.stdout.splitlines():
        if line.startswith('P'):
            _,ply,n,direct,same,local,full,compressed,depleted=line.split()
            n=int(n)
            records.append(dict(panel=g['panel'],game=g['game'],seed=g['seed'],ply=int(ply),n=n,
                direct=float(direct)/max(1,n),same=float(same)/max(1,n),local=float(local)/max(1,n),
                shadow=float(full)/max(1,n),compressed=int(compressed),depleted=int(depleted)))
        else:
            prefix,after,estimate,compressed,*history=line.split('\t')
            name,ply,before=prefix.split(' ',2)
            assert name=='W'
            witnesses.append(dict(panel=g['panel'],game=g['game'],ply=int(ply),history=history,before=before,after=after,
                                  estimate=float(estimate),compressed=bool(int(compressed))))
    return records,witnesses


def defender(g,wanted,out):
    if not wanted:return []
    d=ROOT/g['dir'];side=SIDES[1-SIDES.index(g['attacker'])];seat=SIDES.index(side)
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    trace=list(map(json.loads,gzip.open(d/(side+'.jsonl.gz'),'rt')))
    ops=[]
    for ply,frame in enumerate(frames[:-1]):
        if ply>max(wanted)+1:break
        ops.append('obs '+frame[side])
        if ply%2!=seat:continue
        i=ply//2
        if i>=len(trace):break
        r=trace[i]
        if r.get('decisionSource','search')!='search' or r.get('overflowUpdates',0) or r['positions']>65536:break
        assert r['move']==frames[ply+1]['move']
        ops.append('count '+str(r['positions']))
        if ply-1 in wanted:ops.append('label '+str(ply-1))
        ops.append('move '+r['move'])
    raw=subprocess.run([out/'teacher','label',side],input='\n'.join(ops)+'\n',capture_output=True,text=True,check=True)
    return [dict(panel=g['panel'],game=g['game'],seed=g['seed'],ply=ply,threats=bad,count=n) for ply,bad,n in
            (map(int,line.split()) for line in raw.stdout.splitlines())]


def verify_history(g,w):
    # Rebuild each hypothetical path independently using the course referee. Only the
    # focal side's actual actions and observations enter; all enemy moves come from the witness.
    d=ROOT/g['dir'];side=g['attacker'];seat=SIDES.index(side);other=1-seat
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    b=referee.FowBoard();h=w['history']
    assert len(h)==w['ply']+2
    for ply,entry in enumerate(h):
        last,view=entry.split()
        if ply:
            enemy=(ply-1)%2==other
            assert (last!='-')==enemy
            move=last if enemy else frames[ply]['move']
            action=b.parse_uci(move);assert action in referee.fow_moves(b)
            b.push(action)
        assert referee.observation(b,other==0)==view
        if ply<=w['ply']:assert referee.observation(b,seat==0)==frames[ply][side]
        if ply in (w['ply'],w['ply']+1):
            fen=w['before' if ply==w['ply'] else 'after']
            assert b.fen(promoted=True,en_passant='fen')==referee.FowBoard(fen).fen(promoted=True,en_passant='fen')


def matrix(r,extra):
    x=[1.,r['direct'],r['same'],r['direct']*r['same'],r['local']]
    return x+[r['shadow']] if extra else x


def coefficients(rows,extra):
    families=defaultdict(int)
    for r in rows:families[r['seed']]+=1
    w=np.array([1/(len(families)*families[r['seed']]) for r in rows])
    x=np.array([matrix(r,extra) for r in rows]);y=np.array([r['target'] for r in rows])
    penalty=np.eye(x.shape[1])*.001;penalty[0,0]=0.
    return np.linalg.solve(x.T@(w[:,None]*x)+penalty,x.T@(w*y))


def main(path):
    p=read(path);out=ROOT/'results'/p['id'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    native=ROOT/p['parent']/'sources'
    assert sha(native/'belief.cpp')==read(native.parent/'build.json')['sources']['belief.cpp']
    frozen_teacher=ROOT/'benchmarks/rc1_defender_belief/probe.cpp'
    for src,name in ((HERE/'probe.cpp','probe'),(frozen_teacher,'teacher')):
        subprocess.run(['c++','-O3','-std=c++17','-I',native,src,'-o',out/name],check=True)
    games=select(p);save(out/'selection.json',games)
    with ThreadPoolExecutor(max_workers=4) as workers:
        with (out/'predictions.jsonl').open('x') as predicted,(out/'witnesses.jsonl').open('x') as witness:
            for rs,ws in workers.map(lambda g:attacker(g,p,out),games):
                for bucket,stream in ((rs,predicted),(ws,witness)):
                    for r in bucket:print(json.dumps(r,separators=(',',':')),file=stream)
        save(out/'seal.json',{f:sha(out/f) for f in ('predictions.jsonl','witnesses.jsonl','selection.json','probe','teacher')})
        by_game={(g['panel'],g['game']):g for g in games}
        rows=list(map(json.loads,(out/'predictions.jsonl').read_text().splitlines()))
        for w in map(json.loads,(out/'witnesses.jsonl').read_text().splitlines()):verify_history(by_game[w['panel'],w['game']],w)
        labels=[r for rs in workers.map(lambda g:defender(g,set(g['plies']),out),games) for r in rs]
    def key(r):return (r['panel'],r['game'],r['ply'])
    targets={key(r):r for r in labels}
    groups=defaultdict(list)
    for r in rows:
        t=targets.get(key(r))
        if not t or not r['n']:continue
        r['target']=t['threats']/t['count'];groups[r['panel']].append(r)
    fits=[coefficients(groups['development'],v) for v in (False,True)]
    report={}
    for panel,rs in groups.items():
        scores=defaultdict(list)
        for r in rs:
            predicted=[float(np.clip(np.dot(c,matrix(r,i)),0,1)) for i,c in enumerate(fits)]
            scores[r['seed']].append([(v-r['target'])**2 for v in [r['local'],r['shadow'],*predicted]])
        per=np.array([np.mean(v,axis=0) for v in scores.values()])
        diff=(per[:,3]-per[:,2]).tolist();rng=random.Random(972711)
        boot=sorted(fmean(rng.choices(diff,k=len(diff))) for _ in range(4000))
        allpanel=[r for r in rows if r['panel']==panel]
        n=sum(r['n'] for r in allpanel);empty=sum(r['depleted'] for r in allpanel)
        report[panel]=dict(predictions=len(allpanel),labeled=len(rs),families=len(per),uncertain=sum(0<r['target']<1 for r in rs),
            mse=dict(zip(('onePly','shadow','baseline','enhanced'),map(float,per.mean(axis=0)))),paired95=[boot[99],boot[3899]],
            filters=n,compressed=sum(r['compressed'] for r in allpanel),failed=empty,nonemptyFraction=(n-empty)/n)
    passed=all(r['families']>=15 and r['uncertain']>=12 and r['nonemptyFraction']>=.75 and r['paired95'][1]<0 and r['mse']['enhanced']<r['mse']['baseline']
               for k,r in report.items() if k!='development')
    save(out/'labels.json',labels);save(out/'joined.json',dict(groups))
    save(out/'summary.json',dict(panels=report,passed=passed,fits=[v.tolist() for v in fits],
        hashes={f.name:sha(f) for f in (frozen_teacher,native/'belief.cpp',path,Path(__file__),HERE/'probe.cpp')}))
    print(json.dumps(report))


if __name__=='__main__':main(Path(sys.argv[1]))
