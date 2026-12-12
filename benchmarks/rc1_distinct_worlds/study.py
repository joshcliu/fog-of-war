"""How often do repeated compatible histories crowd distinct boards out of RC1 search?"""
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import shutil
from statistics import fmean, median
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_reply_posterior.study import gz, read
from benchmarks.v5_deadline_reserve.player import wire
import gzip

def inject(source, anchor, replacement):
    assert source.count(anchor)==1,anchor
    return source.replace(anchor,replacement)


def qualify(p,out):
    parent=ROOT/p['parent']
    src=out/'sources'
    src.mkdir()
    for name,digest in read(parent/'build.json')['sources'].items():
        assert shared.sha(parent/'sources'/name)==digest
        shutil.copyfile(parent/'sources'/name,src/name)
    shutil.copyfile(HERE/'probe.hpp',src/'probe.hpp')
    path=src/'search.hpp'
    code=inject(path.read_text(),'#include "threat_search.hpp"','#include "threat_search.hpp"\n#include "probe.hpp"')
    code=inject(code,'    bool king_sampling=false;','    bool measure_sample=false;\n    bool king_sampling=false;')
    code=inject(code,'        carried=next.size();','''        if(measure_sample){
            if(belief.overflow_updates || belief.states.size()>32768)throw std::runtime_error("inexact endpoint");
            auto measured=distinct_forecast(belief,represented,picked,in_actual,min_worlds,rng);
            std::cout<<measured.json()<<std::endl;
            throw SampleMeasured{};
        }
        carried=next.size();''')
    path.write_text(code)
    path=src/'brain.cpp'
    code=inject(path.read_text(),'                        int rounds=prefix?4:opt.rounds;',
                '''                        bot->search->measure_sample=seq==std::stoull(std::getenv("FOGITOS_DIAGNOSTIC_SEQ"));
                        int rounds=prefix?4:opt.rounds;''')
    code=inject(code,'    }catch(const std::exception& e)', '    }catch(const SampleMeasured&){return 0;}catch(const std::exception& e)')
    path.write_text(code)
    shutil.copyfile(HERE/'contracts.cpp',src/'diagnostic_contracts.cpp')
    for source,binary in [('brain.cpp','brain'),('diagnostic_contracts.cpp','contracts')]:
        subprocess.run(['c++','-O3','-std=c++17','-pthread',src/source,'-o',out/binary],check=True)
    subprocess.run([out/'contracts'],check=True)
    shared.save(out/'build.json',dict(brain=shared.sha(out/'brain'),sources={q.name:shared.sha(q) for q in src.iterdir()}))


def inputs(p):
    cases=[]
    for panel,directory in p['archives'].items():
        for file in sorted((ROOT/directory/'match').glob('reserve-*/spec.json')):
            spec=read(file)
            side='black' if spec['color']=='white' else 'white'
            d=file.parent
            command=read(d/'receipt.json')['commands'][int(side=='black')]
            assert command[command.index('--brain')+1].endswith('/'+p['parent']+'/brain')
            seed=int(command[command.index('--seed')+1])
            with gzip.open(d/(side+'.jsonl.gz'),'rt') as f: trace=list(map(json.loads,f))
            eligible=[]
            for i,row in enumerate(trace):
                if row['decisionSource']!='search' or row['overflowUpdates']!=0 or row['bank']<12:break
                if 12<=2*i+int(side=='black')<=72 and 16<=row['positions']<=32768:eligible.append(i)
            index=min(eligible,key=lambda i:sha256(f'{panel}/{spec["id"]}/{i}/unique-boards'.encode()).digest()) if eligible else None
            cases.append(dict(panel=panel,game=spec['id'],directory=str(d.relative_to(ROOT)),side=side,
                              seed=spec['seed'],nativeSeed=seed,index=index))
    assert len(cases)==100
    return cases


def forecast(p,case):
    index=case['index']
    if index is None:return {}
    side=case['side'];seat=int(side=='black');d=ROOT/case['directory']
    frames=gz(d/'replay.json.gz')['frames']
    with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:trace=list(map(json.loads,f))
    cmd=[ROOT/p['output']/'brain','candidate',side[0],str(case['nativeSeed']),ROOT/p['stockfish'],'0']
    env=dict(os.environ,FOGITOS_DIAGNOSTIC_SEQ=str(index+1))
    with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as brain:
        assert brain.stdout.readline().strip()==b'READY'
        last=-1;prior='-'
        for i in range(index+1):
            ply=2*i+seat
            bank=trace[i]['bank']
            views=[f[side] for f in frames[last+1:ply+1]]
            brain.stdin.write(wire(i+1,prior,'-',bank,time.monotonic()+bank-min(2.,bank*.25),views))
            brain.stdin.flush()
            line=brain.stdout.readline()
            if not line:raise RuntimeError(f"premature stop at {i}: {brain.wait()}")
            row=json.loads(line)
            assert row['positions']==trace[i]['positions'],(case['game'],i,row,trace[i]['positions'])
            if i==index:
                assert 'risks' in row
                brain.stdin.close()
                assert brain.wait(timeout=10)==0
                return row
            assert row['choice']!='-' and not row['empty'] and not row['overflowUpdates']
            prior=frames[ply+1]['move']
            assert prior==trace[i]['move']
            last=ply


def label(c,row):
    if not row:return None
    frames=gz(ROOT/c['directory']/'replay.json.gz')['frames']
    ply=c['index']*2+int(c['side']=='black')
    board=referee.FowBoard()
    for f in frames[1:ply+1]:board.push(board.parse_uci(f['move']))
    assert referee.observation(board,board.turn)==frames[ply][c['side']]
    assert set(row['risks'])=={m.uci() for m in referee.fow_moves(board)}
    uncertain=[]
    restored=[]
    for move,(full,old,new) in row['risks'].items():
        board.push(board.parse_uci(move))
        loss=board.king(board.turn) is not None and board.is_attacked_by(board.turn,board.king(not board.turn))
        board.pop()
        if full in (0,1):assert old==new==float(loss)==full
        else:
            uncertain.append(((old-full)**2,(new-full)**2,(old-loss)**2,(new-loss)**2))
            if old==0 and new>0 and loss:restored.append(move)
    return dict(panel=c['panel'],seed=c['seed'],game=c['game'],ply=ply,positions=row['positions'],
        old=row['oldBoards'],new=row['extendedBoards'],goal=min(256,row['positions']),histories=row['carriedHistories'],
        carried=row['carriedBoards'],fresh=row['fresh'],uncertain=len(uncertain),restored=restored,
        mse=[fmean(v) for v in zip(*uncertain)] if uncertain else None)


def summarize(rows):
    rows=[r for r in rows if r]
    panels={}
    rng=random.Random(85021)
    families=defaultdict(list)
    for r in rows:
        if r['mse']:families[r['panel'],r['seed']].append(r['mse'])
    gains={}
    for name in sorted({r['panel'] for r in rows}):
        subset=[r for r in rows if r['panel']==name]
        means=[[fmean(v) for v in zip(*ms)] for (p,s),ms in families.items() if p==name]
        assert means
        gains[name]=[r[0]-r[1] for r in means]
        panels[name]=dict(positions=len(subset),affected=sum(r['old']<r['new'] for r in subset),
            substantial=sum(r['new']-r['old']>=.05*r['goal'] for r in subset),
            extraBoards=sum(r['new']-r['old'] for r in subset),restoredActualThreatPositions=sum(bool(r['restored']) for r in subset),
            uncertain=sum(bool(r['uncertain']) for r in subset),mse=[fmean(v) for v in zip(*means)])
    boots=sorted(fmean(fmean(rng.choices(v,k=len(v))) for v in gains.values()) for _ in range(5000))
    passed=(sum(s['substantial'] for s in panels.values())>=16 and boots[124]>0 and
        all(s['mse'][1]<s['mse'][0] and s['mse'][3]<=s['mse'][2] for s in panels.values()) and
        any(r['restored'] for r in rows))
    return dict(panels=panels,covered=len(rows),fullBeliefMSEGainPaired95=[boots[124],boots[4874]],playingGate=passed)


def run(path):
    p=read(path);out=ROOT/p['output'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    for name,digest in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==digest,name
    qualify(p,out)
    cases=inputs(p);shared.save(out/'selection.json',cases)
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    def one(c,lane):
        dest=out/c['panel']/c['game'];dest.mkdir(parents=True)
        shared.save(dest/'case.json',c)
        r=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,'--case',dest],dest/'worker',lane,timeout=900)
        if r['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1250:])
        return dict(ok=True,id=c['game'],panel=c['panel'])
    def publish(r):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(r),file=f)
        print(r,flush=True)
    done=shared.schedule(cases,alloc['lanes'],one,publish)
    assert len(done)==len(cases) and all(r['ok'] for r in done)
    files=[out/c['panel']/c['game']/'forecast.json' for c in cases]
    shared.save(out/'sealed.json',{str(f.relative_to(out)):shared.sha(f) for f in files})
    rows=[label(c,read(f)) for c,f in zip(cases,files)]
    shared.save(out/'labels.json',rows)
    shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:
        dest=Path(sys.argv[3]);shared.save(dest/'forecast.json',forecast(read(path),read(dest/'case.json')))
    else:run(path)
