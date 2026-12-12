"""Measure what a one-, three-, or five-ply private filter misses in the opponent's history."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import shutil
from statistics import fmean,median
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.rc1_defender_belief.study import HERE,read,sha,save,SIDES


def one(g,rows,out,depths):
    d=ROOT/g['dir']
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    side=SIDES[1-SIDES.index(g['attacker'])]
    seat=SIDES.index(side)
    targets={r['ply']+1:r for r in rows if 0<r['target']<1}
    control=next((r for r in rows if r['target'] in (0,1)),None)
    if control:targets[control['ply']+1]=control
    if not targets:return []
    instructions=[];fens=[];queries=[]
    board=referee.FowBoard()
    for ply in range(max(targets)+1):
        fens.append(board.fen(en_passant='fen',promoted=True))
        instructions.append('o '+frames[ply][side])
        if ply in targets:
            r=targets[ply]
            n=r['targetBoards'];threats=round(r['target']*n)
            assert board.turn==(side=='white') and abs(threats-r['target']*n)<1.e-8
            instructions.append(f'verify {threats} {n}')
            for depth in depths:
                ops=[]
                for t in range(ply-depth,ply+1):
                    ops.append('o '+frames[t][side])
                    if t<ply and t%2==seat:ops.append('m '+frames[t+1]['move'])
                instructions.append(f'suffix {depth} {len(ops)} '+fens[ply-depth])
                instructions.extend(ops)
                queries.append((r,depth))
        if ply<max(targets):
            m=frames[ply+1]['move']
            if ply%2==seat:instructions.append('m '+m)
            board.push(board.parse_uci(m))
    raw=subprocess.run([out/'memory',side],input='\n'.join(instructions)+'\n',capture_output=True,text=True,check=True)
    values=[]
    for line,(r,depth) in zip(raw.stdout.splitlines(),queries,strict=True):
        depth_read,threats,n=map(int,line.split())
        assert depth==depth_read and 0<=threats<=n<=r['targetBoards'] and n>=1
        if r['target'] in (0,1):assert threats/n==r['target']
        values.append(dict(game=g['game'],panel=g['panel'],seed=g['seed'],ply=r['ply'],depth=depth,
            threats=threats,n=n,target=r['target'],teacherN=r['targetBoards'],estimated=r['hidden'],direct=r['direct']))
    return values


def main(path):
    p=read(path);source=ROOT/p['archive']
    forecast=read(source/'protocol.json')
    out=ROOT/'results'/p['id'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    native=ROOT/forecast['parent']/'sources'
    subprocess.run(['c++','-O3','-std=c++17','-I',native,HERE/'memory.cpp','-o',out/'memory'],check=True)
    games=read(source/'selection.json'); groups=defaultdict(list)
    for panel,rows in read(source/'joined.json').items():
        for r in rows:groups[panel,r['game']].append(r)
    with ThreadPoolExecutor(max_workers=4) as workers:
        pieces=list(workers.map(lambda g:one(g,groups[g['panel'],g['game']],out,p['depths']),games))
    rows=[r for group in pieces for r in group]
    panels={}
    for panel in forecast['panels']:
        panels[panel]={}
        for depth in p['depths']:
            active=[r for r in rows if r['panel']==panel and r['depth']==depth and 0<r['target']<1]
            seeds=defaultdict(list)
            for r in active:seeds[r['seed']].append(r)
            def avg(metric):return fmean(fmean(metric(x) for x in family) for family in seeds.values())
            panels[panel][depth]=dict(uncertain=len(active),families=len(seeds),mse=avg(lambda r:(r['threats']/r['n']-r['target'])**2),
                 absoluteError=avg(lambda r:abs(r['threats']/r['n']-r['target'])),coverage=avg(lambda r:r['n']/r['teacherN']),
                 predictedMse=avg(lambda r:(r['estimated']-r['target'])**2))
    save(out/'rows.json',rows)
    save(out/'summary.json',dict(panels=panels,certifiedSubsets=len(rows),exactControls=sum(r['target'] in (0,1) for r in rows),
        sources={f.name:sha(f) for f in (path,source/'joined.json',native/'belief.cpp',HERE/'memory.cpp',Path(__file__))}))
    print(json.dumps(panels))


if __name__=='__main__':main(Path(sys.argv[1]))
