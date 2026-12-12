"""Paired material-loss continuations. Only referee orchestration has the true position."""
from contextlib import ExitStack
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.arena_v7_material.register_forks import NAME, PLAN, read
from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.greek_gift_model.audit_expert_forks import check_game
from benchmarks.arena_v7_material.safer import select
from benchmarks.v5_deadline_reserve.player import Worker, wire

shared=forks.shared
live=forks.live


def build(plan,out):
    tree=out/'sources'
    shutil.copytree(ROOT/plan['source'],tree)
    path=tree/'brain.cpp'
    code=path.read_text()
    marker='            if(line=="LABACTUAL"){'
    assert code.count(marker)==1
    command=r'''            if(line=="LABMATERIALROOTS"){
                if(!bot || empty) std::cout<<"{\"roots\":[]}"<<std::endl;
                else lab::private_roots(*bot);
                continue;
            }
            if(line=="LABMATERIALVALUES"){
                std::cout<<"{";
                if(bot && !empty && bot->search->actual){
                    const auto& info=*bot->search->actual;
                    std::cout.precision(17);
                    for(size_t i=0;i<info.actions.size();++i){
                        if(i) std::cout<<",";
                        std::cout<<quote(uci(info.actions[i]))<<":"<<info.utilities.at(i);
                    }
                    std::cout.precision(6);
                }
                std::cout<<"}"<<std::endl;
                continue;
            }
'''
    path.write_text(code.replace(marker,command+marker))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',path,'-o',out/'brain'],check=True)
    shared.save(out/'build.json',dict(brain=shared.sha(out/'brain'),sources={f.name:shared.sha(f) for f in tree.iterdir()}))


def reconstruct(p,case,exe,rounds,scope):
    g=live.Game()
    seq=[0,0]; previous=['-','-']
    actors=[]; configs=[]; log=[]
    for s in range(2):
        args=SimpleNamespace(brain=str(exe),engine=str(ROOT/p['stockfish']),seed=case['seed']+1000000*s,
                             rounds=rounds,role='candidate',laboratory=False)
        configs.append(args)
        workers=[]
        for role in ('candidate','standby'):
            w=Worker(args,role,'wb'[s])
            scope.callback(w.close);workers.append(w)
        actors.append(workers)
    for ply,frame in enumerate(case['prefix']):
        s=g.seat
        assert live.end(g) is None and frame==g.frames[-1]
        for i,seatname in enumerate(('white','black')):
            g.pending[i].append(frame[seatname])
        bank=frame['clocks'][s]
        deadline=time.monotonic()+bank-min(2.,.25*bank)
        seq[s]+=1
        msg=wire(seq[s],previous[s],'-',bank,deadline,g.pending[s])
        g.wire_input[s].extend([*g.pending[s],str(bank)])
        g.pending[s].clear()
        for w in actors[s]:w.send(msg)
        answers=[w.read(deadline+30) for w in actors[s]]
        assert all(r and r['seq']==seq[s] for r in answers)
        primary,standby=answers
        legal={m.uci() for m in live.referee.fow_moves(g.board)}
        assert primary['choice'] in legal|{'-'} and standby['choice'] in legal
        log.append({k:primary.get(k) for k in ('choice','positions','iterations','rootWorlds','carriedWorlds','strategy')})
        final=ply==case['ply']
        clocks=case['postDecisionClocks'] if final else case['prefix'][ply+1]['clocks']
        recorded=case['native'] if final else case['prefix'][ply+1]['move']
        assert clocks[1-s]==frame['clocks'][1-s] and 0<=clocks[s]-2<=bank+.00001 and recorded in legal
        g.clocks[s]=clocks[s]-2
        previous[s]=recorded
        if final:
            assert s==int(case['side']=='black')
            break
        assert live.commit(g,{'move':recorded}) is None
    seats=[]
    for i,workers in enumerate(actors):
        seat=live.Seat(live.CONTROL,configs[i],'wb'[i],workers,(seq[i],previous[i]))
        scope.callback(seat.close);seats.append(seat)
    return g,seats,log


def worker(p,case,out,fixed):
    frozen=ROOT/p['frozenExperiment']
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(frozen/'model'),
                      FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_PYTHON=str(ROOT/p['modelPython']),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    if fixed:
        with ExitStack() as scope:
            _,_,expected=reconstruct(p,case,frozen/'brain',8,scope)
    with ExitStack() as scope:
        g,seats,log=reconstruct(p,case,ROOT/p['output']/'brain',8 if fixed else 0,scope)
        if fixed: assert log==expected
        focal=seats[g.seat].workers[0]
        start=time.monotonic()
        roots=[]; utilities={}
        if log[-1]['rootWorlds'] and log[-1]['choice']!='-':
            roots=forks.lab(focal,'LABMATERIALROOTS')['roots']
            assert len(roots)==log[-1]['rootWorlds']
            utilities=forks.lab(focal,'LABMATERIALVALUES')
            assert all(math.isfinite(v) for v in utilities.values())
        choice=select(roots,utilities,case['native'],case['side'],case['prefix'][-1][case['side']])
        choice.update(elapsed=time.monotonic()-start,rootCount=len(roots),rebuilt=log[-1]['choice'])
        shared.save(out/'choice.json',dict(id=case['id'],native=case['native'],roots=roots,utilities=utilities,**choice))
        shared.save(out/'prefix.json',log)
        moves=dict(original=case['native'],safer=case['native'] if fixed else choice['move'])
        seed=case['future']+(500000 if fixed else 0)
        same=moves['safer']==moves['original']
        order=list(moves) if fixed or not same else ['original']
        random.Random(seed).shuffle(order)
        arms={};scores={}
        for label in order:
            path=out/(label+'.json.gz')
            receipt=forks.continuation(g,seats,case,moves[label],seed,out,label,fixed)
            arms[label]=receipt
            if not fixed:
                scores[label],_=check_game(case,path,moves[label],receipt['outcome'])
        if len(order)==2:
            a,b=arms.values()
            assert a['probes']==b['probes'] and a['postDecisionClocks']==b['postDecisionClocks']==case['postDecisionClocks']
            for x,y in zip(a['snapshot'],b['snapshot'],strict=True):
                assert x['seq']==y['seq'] and x['workers']==y['workers']
            if fixed: assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and not a['outcome'].get('failedSide')
        else:
            scores['safer']=scores['original']
        shared.save(out/'branches.json',dict(order=order,seed=seed,moves=moves,arms=arms,sharedContinuation=same and not fixed))
        return dict(id=case['id'],side=case['side'],ply=case['ply'],original=case['native'],safer=choice['move'],reason=choice['reason'],
                    selectorSeconds=choice['elapsed'],rebuilt=choice['rebuilt'],scores=scores,
                    failures={k:v['outcome']['failedSide'] for k,v in arms.items() if v['outcome'].get('failedSide')},played=len(arms))


def summary(rows):
    assert len(rows)==len({r['id'] for r in rows})==37
    rows=sorted(rows,key=lambda r:r['id'])
    pairs=[(r['scores']['original'],r['scores']['safer']) for r in rows]
    diffs=[b-a for a,b in pairs]
    rng=random.Random(2843900101)
    boot=sorted(sum(rng.choices(diffs,k=37))/37 for _ in range(20000))
    return dict(cases=37,switched=sum(r['original']!=r['safer'] for r in rows),
                scoredGames=sum(r['played'] for r in rows),original=sum(a for a,b in pairs),safer=sum(b for a,b in pairs),
                transitions=dict(Counter(f'{a:g} to {b:g}' for a,b in pairs)),meanGain=sum(diffs)/37,paired95=[boot[499],boot[19499]],
                forfeits={r['id']:r['failures'] for r in rows if r['failures']},rows=rows)


def run(p,cases,out):
    assert forks.state()==1
    for key,digest in (p['remoteHashes']|p['hashes']).items():assert shared.sha(ROOT/key)==digest,key
    out.mkdir(exist_ok=False);shutil.copyfile(PLAN,out/'protocol.json')
    build(p,out)
    allocation=shared.hardware(p['resources'],len(cases));shared.save(out/'allocation.json',allocation)
    lanes=shared.bounded.LANES=allocation['lanes']
    pilots=[min((i for i,c in enumerate(cases) if c['side']==side),key=lambda i:cases[i]['ply']) for side in ('white','black')]
    for stage,indices in [('qualification',pilots),('forks',sorted(range(len(cases)),key=lambda i:-cases[i]['ply']))]:
        def one(i,lane):
            dest=out/stage/cases[i]['id'];dest.mkdir(parents=True,exist_ok=False)
            proc=shared.bounded.run_logged([sys.executable,'-Bu',__file__,stage,str(i)],dest/'worker',lane,timeout=3600)
            if proc['returncode']:raise RuntimeError(f"{cases[i]['id']} "+(dest/'worker/stderr.txt').read_text()[-1500:])
            return dict(ok=True,row=read(dest/'receipt.json'))
        def close(record):
            with (out/(stage+'-closed.jsonl')).open('a') as stream:print(json.dumps(record),file=stream)
        closed=shared.schedule(indices,lanes,one,close)
        if not all(r['ok'] for r in closed) or len(closed)!=len(indices):
            shared.save(out/'failure.json',dict(stage=stage,closed=closed));raise RuntimeError('Incomplete '+stage)
        if stage=='forks':shared.save(out/'result.json',summary([r['row'] for r in closed]))


if __name__=='__main__':
    p=read(PLAN);cases=read(ROOT/p['roster'])['cases'];out=ROOT/p['output']
    if len(sys.argv)==1:
        with forks.compute_slot(NAME):run(p,cases,out)
    else:
        stage=sys.argv[1];case=cases[int(sys.argv[2])];assert stage in ('qualification','forks')
        dest=out/stage/case['id']
        shared.save(dest/'receipt.json',worker(p,case,dest,stage=='qualification'))
