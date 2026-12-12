"""Equal-clock test of the qualified solver optimization on frozen Fogitos RC1."""
import gzip
import json
import os
from pathlib import Path
import random
import shutil
from statistics import median
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.rc1_fused_solver.build import build
from benchmarks.v5_deadline_reserve.ablation import command as actor
from benchmarks.v5_deadline_reserve.contracts import run as check_deadline
from benchmarks.v5_deadline_reserve.study import read
SIDES=population.SIDES


def command(plan,role,seed,log,rounds=0,enable=True):
    cmd=actor(plan,role,seed,log,rounds)
    return ['/usr/bin/env','FOGITOS_FUSED_SOLVER='+str(int(enable)),*cmd] if role=='candidate' else cmd


def qualify(p,out):
    assert read(ROOT/p['diagnostic'])['qualifies']
    build((ROOT/p['reserveBrain']).parent,out)
    bench=out/'bench'
    subprocess.run(['c++','-O3','-std=c++17','-pthread','-I',out/'sources','-I',ROOT/'benchmarks/rc1_solver_frontier',
                    HERE/'bench.cpp','-o',bench],check=True)
    subprocess.run([bench,'fixture','fused','check','-'],check=True)
    same={}
    for case in p['fixtures']:
        for mode in ('parent','fused'):
            subprocess.run([bench,ROOT/case,mode,'check',out/(Path(case).stem+'-'+mode)],check=True)
        for kind in ('state','policy','transient'):
            hashes=[shared.sha(out/(Path(case).stem+'-'+mode+'.'+kind)) for mode in ('parent','fused')]
            assert hashes[0]==hashes[1],(case,kind)
            same[case+'-'+kind]=hashes[0]
    parity={}
    for role,enabled in [('reserve',False),('candidate',False),('candidate',True)]:
        key=role+'-'+str(enabled);log=out/(key+'.jsonl')
        g=referee.run_match(command(p,role,p['safetySeed'],log,4,enabled),
            [sys.executable,str(ROOT/'vendor/mit-starter/baseline.py'),'--seed','483'],max_plies=10)
        assert not g.get('failedSide')
        rows=list(map(json.loads,log.read_text().splitlines()))
        assert len(rows)>=3 and all(bool(r.get('fusedSolver'))==enabled for r in rows)
        parity[key]=[{k:r[k] for k in ('move','positions','strategy','rootWorlds','iterations','expansions')} for r in rows]
    assert parity['reserve-False']==parity['candidate-False']==parity['candidate-True']
    with patch.dict(os.environ,FOGITOS_FUSED_SOLVER='1'):
        deadline=check_deadline(out/'brain',ROOT/p['stockfish'])
    shared.save(out/'qualification.json',dict(parity=parity,identicalFrontiers=same,deadline=deadline))


def play(plan,d):
    with patch.object(population,'command',command):population.play(plan,d)
    row=read(d/'score.json');seat=SIDES.index(row['color']);counts={}
    for i,side in enumerate(SIDES):
        with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:traces=list(map(json.loads,f))
        searched=[r for r in traces if r.get('decisionSource','search')=='search']
        assert all(bool(r.get('fusedSolver'))==(i==seat) for r in searched)
        counts[side]=dict(moves=len(searched),iterations=sum(r['iterations'] for r in searched),
                          expansions=sum(r['expansions'] for r in searched),
                          medianIterations=median([r['iterations'] for r in searched]) if searched else None)
    row['work']=counts;shared.save(d/'game.json',row)


def main(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for f,digest in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/f)==digest,f
    qualify(p,out)
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers']);shared.save(out/'allocation.json',alloc)
    shared.bounded.LANES=alloc['lanes'];(out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    def one(spec,lane):
        d=out/spec['stage']/spec['id'];d.mkdir(parents=True,exist_ok=False);shared.save(d/'spec.json',spec)
        rec=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,d],d/'worker',lane,timeout=2400)
        if rec['returncode']:raise RuntimeError((d/'worker/stderr.txt').read_text()[-1200:])
        return read(d/'game.json')
    def publish(r):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(r),file=f)
        print(r.get('id'),r.get('points'),r.get('error',''),flush=True)
    for stage in ('safety','match'):
        count,first=(1,p['safetySeed']) if stage=='safety' else (25,p['firstSeed'])
        games=[dict(stage=stage,id=f'{op}-{s}-{c}',seed=s,color=c,arm='candidate',opponent=op)
            for op in ('reserve','frozen') for s in range(first,first+count) for c in SIDES]
        random.Random(first).shuffle(games)
        rows=shared.schedule(games,alloc['lanes'],one,publish)
        assert len(rows)==len(games) and all(r['ok'] for r in rows)
        if stage=='safety':assert all(not r['failedSide'] and r['work'][r['color']]['moves']>0 for r in rows)
    report={}
    for op in ('reserve','frozen'):
        subset=[r for r in rows if r['opponent']==op];assert len({(r['seed'],r['color']) for r in subset})==50
        report[op]=dict(**shared.stats(subset),wdl=[sum(r['points']==p for r in subset) for p in (1,.5,0)],
            ownForfeits=sum(r['failedSide']==r['color'] for r in subset),
            onBoardGames=sum(not r['failedSide'] for r in subset),onBoardPoints=sum(r['points'] for r in subset if not r['failedSide']))
    report['advance']=report['reserve']['points']>=28 and report['reserve']['paired95'][0]>.5 and report['frozen']['points']>=30 and all(
        r['ownForfeits']==0 and r['onBoardPoints']>r['onBoardGames']/2 for r in (report['reserve'],report['frozen']))
    shared.save(out/'summary.json',report)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:play(read(path),Path(sys.argv[2]))
    else:main(path)
