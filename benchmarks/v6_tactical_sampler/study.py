"""Paired fixed-model coverage comparison. Full board labels enter only after selection."""
import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[name]='1'
import numpy as np
from benchmarks.v6_invisible_forks.panel import inspect,selected
from benchmarks.v6_simulated_belief.study import save,sha

def read(path):return json.loads(Path(path).read_text())

def weights(roots,x,forecast):
    if not len(roots):return np.empty(0)
    h=np.flatnonzero(x[0]==13)
    score=np.log(forecast[h,roots[:,h]].clip(1e-9,1)).sum(1)/4
    p=np.exp(score-score.max())
    return .25/len(roots)+.75*p/p.sum()

def native(lib):
    f=ctypes.CDLL(str(lib)).tactical_draws
    iarr=np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS')
    darr=np.ctypeslib.ndpointer(dtype=np.float64,flags='C_CONTIGUOUS')
    f.argtypes=[ctypes.c_int,ctypes.c_int,iarr,iarr,iarr,iarr,darr,ctypes.c_int,ctypes.c_int,iarr]
    f.restype=ctypes.c_int
    return f

def tactical_draw(control,boards,edges,mass,f):
    result=np.ascontiguousarray(control,dtype=np.int32).copy()
    if len(boards)<=32:return result,0
    signatures=sorted(set().union(*edges))
    if not signatures:return result,0
    royal=boards==6
    assert (royal.sum(1)==1).all()
    ix={e:i for i,e in enumerate(signatures)}
    moves={m:i for i,m in enumerate(sorted({e.split('.')[0] for e in signatures}))}
    offsets=np.cumsum([0]+[len(es) for es in edges],dtype=np.int32)
    flat=np.asarray([ix[e] for group in edges for e in sorted(group)],dtype=np.int32)
    labels=np.array([moves[e.split('.')[0]] for e in signatures],np.int32)
    swaps=f(len(boards),len(signatures),royal.argmax(1).astype(np.int32),offsets,flat,labels,
            np.ascontiguousarray(mass,np.float64),result.shape[1],len(result),result)
    return result,int(swaps)

def grade(ex,forecast,f,draws):
    roots=ex['roots'];edges=ex['edges']
    noise=np.random.default_rng(ex['seed']).gumbel(size=(draws,len(roots)))
    control=selected(roots,ex['x'],forecast,noise)
    start=time.process_time()
    tactical,swaps=tactical_draw(control,roots,edges,weights(roots,ex['x'],forecast),f)
    cpu=time.process_time()-start
    arms={'current':control,'tactical':tactical,'allCandidates':np.arange(len(roots))[None,:]}
    hashes={a:hashlib.sha256(np.ascontiguousarray(v,dtype='<i4').tobytes()).hexdigest() for a,v in arms.items()}
    actual=ex['replies'];actual_moves={s.split('.')[0] for s in actual};safe=ex['legal']-actual_moves
    king=np.flatnonzero(ex['truth']==6).item();hidden=ex['x'][0,king]==13
    metrics={};unions={}
    for a,batch in arms.items():
        scores=defaultdict(list);unions[a]=[]
        for ids in batch:
            assert len(set(ids))==len(ids)
            seen=set().union(*(edges[i] for i in ids))
            threats={s.split('.')[0] for s in seen}
            kings=set(np.nonzero(np.any(roots[ids]==6,axis=0))[0])
            unions[a].append((seen,threats,kings))
            if hidden:scores['king'].append(float(king in kings))
            if actual:
                scores['threat'].append(len(actual&seen)/len(actual))
                scores['unsafeMoves'].append(len(actual_moves&threats)/len(actual_moves))
            if safe:scores['falseAlert'].append(len(safe&threats)/len(safe))
        metrics[a]={k:float(np.mean(scores[k])) if scores[k] else None for k in ('king','threat','unsafeMoves','falseAlert')}
    for (e0,a0,k0),(e1,a1,k1) in zip(unions['current'],unions['tactical']):
        assert e0<=e1 and k0<=k1 and len(a1-a0)<=1
    return {**{k:ex[k] for k in ('game','family','opponent','ply','pool','panels')},'trueReplies':len(actual),
       'drawHashes':hashes,'swaps':swaps,'drawCount':draws,'selectorCpuSeconds':cpu,'metrics':metrics}

def stats(rows):
    rng=np.random.default_rng(2251357001);report={}
    for panel,rr in [('silent',[r for r in rows if 'silent' in r['panels']]),
                     ('representative',[r for r in rows if 'representative' in r['panels']]),
                     ('wideSilent',[r for r in rows if 'silent' in r['panels'] and r['pool']>32])]:
        report[panel]={}
        for m in ('threat','unsafeMoves','king','falseAlert'):
            games=defaultdict(list)
            for r in rr:
                if r['metrics']['current'][m] is not None:games[r['game']].append(r)
            if not games:
                report[panel][m]={'games':0};continue
            vals=np.array([[np.mean([r['metrics'][a][m] for r in turns]) for a in ('current','tactical','allCandidates')] for turns in games.values()])
            # One game per opening family, verified before inference.
            families={r[0]['family'] for r in games.values()}
            assert len(families)==len(games)
            diff=vals[:,1]-vals[:,0]
            bounds=np.quantile(diff[rng.integers(len(diff),size=(4000,len(diff)))].mean(1),[.025,.975])
            report[panel][m]=dict(positions=sum(len(g) for g in games.values()),games=len(games),
                      current=float(vals[:,0].mean()),tactical=float(vals[:,1].mean()),ceiling=float(vals[:,2].mean()),
                      gain=float(diff.mean()),interval=bounds.tolist())
    return report

def main():
    import torch
    from benchmarks.v6_simulated_belief.model import Belief
    ap=argparse.ArgumentParser();ap.add_argument('--plan',required=True);args=ap.parse_args()
    p=read(args.plan);assert os.environ.get('FOW_GPU_PILOT')=='1'
    for path,digest in p['hashes'].items():
        if sha(path)!=digest:raise ValueError('Input hash changed: '+path)
    roster=read(p['roster']);assert len(roster)==len({g['family'] for g in roster})==56
    out=Path(p['output']);out.mkdir(exist_ok=False);save(out/'protocol.json',p)
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        pool=str(Path(tmp)/'pool');lib=str(Path(tmp)/'tactical.so')
        subprocess.run(['c++','-O3','-std=c++17','-I',p['source'],'benchmarks/v6_invisible_forks/pool.cpp','-o',pool],check=True)
        subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC','benchmarks/v6_tactical_sampler/bridge.cpp','-o',lib],check=True)
        f=native(lib)
        with ProcessPoolExecutor(max_workers=p['workers']) as executor:
            pending={executor.submit(inspect,({**g,'side':side},p,pool)):side for g in roster for side in ('black','white')}
            torch.set_num_threads(1);pair=[]
            for lock in read(p['baseline']):
                path=Path(p['baseline']).parent/lock['weights'];assert sha(path)==lock['sha256']
                net=Belief().cuda()
                net.load_state_dict(torch.load(path,map_location='cuda',weights_only=True));pair.append(net.eval())
            for count,done in enumerate(as_completed(pending),1):
                examples=done.result()
                if examples:
                    with torch.inference_mode():
                        x=torch.from_numpy(np.stack([e['x'] for e in examples])).cuda()
                        prob=(sum(m(x) for m in pair)/len(pair)).cpu().numpy()
                    rows.extend(dict(grade(e,pred,f,p['rootDraws']),seat=pending[done]) for e,pred in zip(examples,prob,strict=True))
                if count%12==0:print('graded',count,'of',len(pending),'private streams;',len(rows),'distinct decisions',flush=True)
    rows.sort(key=lambda r:(r['game'],r['ply']))
    save(out/'positions.json',rows)
    s=stats(rows); primary=s['silent']
    gate=(primary['threat']['games']>=20 and primary['threat']['interval'][0]>0 and
          primary['falseAlert']['interval'][1]<=.01 and primary['king']['gain']>=-1e-12)
    result=dict(games=len(roster),positions=len(rows),empty=sum(r['pool']==0 for r in rows),
        changedPositions=sum(r['swaps']>0 for r in rows),gate=bool(gate),metrics=s,positionHash=sha(out/'positions.json'))
    save(out/'result.json',result)
    print('QUALIFIED FOR GAMES' if gate else 'NO ADVANCEMENT',flush=True)
if __name__=='__main__':main()
