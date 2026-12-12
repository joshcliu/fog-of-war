"""Private transcript replay at fixed work. Referee labels are confined to post-choice grading."""
from collections import Counter
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
from zipfile import ZipFile

from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_tactical_sampler.verify_release import check_native, scorer_env, referee
from benchmarks.v7_alias_attack import build

ROOT=build.ROOT
HERE=build.HERE

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def write(p,x):
    with p.open('x') as f:
        json.dump(x,f,indent=2)
        f.write('\n')

def private_turns(frames, side, limit):
    start=int(side=='black')
    for i in range(start, min(len(frames)-1,start+2*limit),2):
        received=[frames[k][side] for k in range(max(0,i-1),i+1)]
        yield i, '-' if i<2 else frames[i-1]['move'], received, frames[i]['clocks'][start]

def replay(brain, engine, env, seed, frames, side, limit):
    args=SimpleNamespace(brain=str(brain),engine=str(engine),seed=seed,rounds=4)
    with patch.dict(os.environ,env), closing(Worker(args,'candidate',side[0])) as worker:
        rows=[]
        for count,(ply,own,views,bank) in enumerate(private_turns(frames,side,limit),1):
            end=time.monotonic()+bank
            worker.send(wire(count,own,'-',bank,end,views))
            row=worker.read(end+5)
            assert row and row['seq']==count
            rows.append({'ply':ply, 'move':row['choice'],
                         **{k:v for k,v in row.items() if k.startswith('alias')}})
        return rows

def grade(frames, side, rows):
    board=referee.FowBoard()
    counts=Counter({referee.position_key(board):1})
    index={r['ply']:r for r in rows}
    grades=[]
    for i, f in enumerate(frames[:-1]):
        if i in index:
            r=index[i]
            legal={m.uci() for m in referee.fow_moves(board)}
            assert r['move']=='-' or r['move'] in legal
            if r.get('aliasSwitch'):
                assert r['aliasOrdinary'] in legal and r['aliasOrdinary']!=r['move']
                record={'ply':i,'move':r['move'],'native':r['aliasOrdinary'],'graded':False}
                if i+2<len(frames):
                    response=frames[i+2]['move']
                    defender=not board.turn
                    obs=('white' if defender else 'black')
                    actual=board.parse_uci(frames[i+1]['move'])
                    board.push(actual)
                    menu={m.uci() for m in referee.fow_moves(board)}
                    board.pop()
                    wins=[]
                    for m in (r['aliasOrdinary'],r['move']):
                        board.push(board.parse_uci(m))
                        key=referee.position_key(board); counts[key]+=1
                        same=(referee.observation(board,defender)==frames[i+1][obs] and
                              {x.uci() for x in referee.fow_moves(board)}==menu and
                              not referee.outcome(board,counts))
                        if same:
                            board.push(board.parse_uci(response))
                            wins.append(board.is_attacked_by(not defender,board.king(defender)))
                            board.pop()
                        counts[key]-=1; board.pop()
                    if len(wins)==2:
                        record.update(graded=True,nativeWonImmediately=wins[0],alternativeWonImmediately=wins[1])
                grades.append(record)
        board.push(board.parse_uci(frames[i+1]['move']))
        counts[referee.position_key(board)]+=1
    return grades

def run(plan, dest):
    dest.mkdir(parents=True,exist_ok=False)
    out=dest/'candidate'
    out.mkdir()
    build.build(build.BASE,out)
    base=dest/'parent'
    base.mkdir()
    with ZipFile(ROOT/'dist/fogitos-v7-tactical32.zip') as archive:
        for p in (out/'sources').iterdir():
            if p.name not in ('brain.cpp','alias_attack.hpp'):
                assert p.read_bytes()==archive.read('native/'+p.name)
        assert (build.BASE/'brain.cpp').read_bytes()==archive.read('native/brain.cpp')
    subprocess.run(['c++','-std=c++17','-O3','-pthread',build.BASE/'brain.cpp','-o',base/'brain'],check=True)
    model=ROOT/'results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model'
    env=scorer_env(ROOT,sys.executable)|{'FOW_PRIOR_MODEL':str(model),'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    engine=ROOT/'results/arena-openings-v1/reference/assets/stockfish14'
    parity={side:check_native(side,[(base/'brain',engine,env|{'FOGITOS_ALIAS_ATTACK':'0'}),
                                    (out/'brain',engine,env|{'FOGITOS_ALIAS_ATTACK':'0'})])
            for side in ('white','black')}
    write(dest/'parity.json',parity)
    sources=[]
    for n,spec in enumerate(plan['cases']):
        path=ROOT/spec['path']
        assert digest(path)==spec['sha256']
        frames=json.load(gzip.open(path,'rt'))['frames']
        rows=replay(out/'brain',engine,env|{'FOGITOS_ALIAS_ATTACK':'1'},plan['seed']+n,frames,
                    spec['side'],plan['ownMoves'])
        write(dest/f'private-{n}.json',rows)
        grades=grade(frames,spec['side'],rows)
        r={'path':spec['path'],'color':spec['side'],'decisions':len(rows),
           'completed':sum(bool(t.get('aliasComplete')) for t in rows),
           'expired':sum(bool(t.get('aliasExpired')) for t in rows),
           'alternativesWithSameInput':sum(t.get('aliasMatchedAlternatives',0)>0 for t in rows),
           'positiveTacticalDifference':sum(t.get('aliasPositiveTactics',0)>0 for t in rows),
           'switches':len(grades),'postChoiceGrades':grades}
        write(dest/f'grade-{n}.json',r)
        sources.append(r)
        print(json.dumps({k:v for k,v in r.items() if k not in ('path','postChoiceGrades')}),flush=True)
    write(dest/'result.json',{'cases':sources,'compiled':digest(out/'brain'),'parityDecisions':sum(map(len,parity.values()))})

if __name__=='__main__':
    plan=json.loads(Path(sys.argv[1]).read_text())
    assert all(digest(ROOT/f)==h for f,h in plan['pins'].items())
    with compute_slot(plan['id']):
        run(plan, ROOT/plan['output'])
