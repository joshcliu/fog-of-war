"""Select one Black decision prospectively, then clone both live v7 seats."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.v8_black_defense.build import build

live, shared = forks.live, forks.shared


def configure(p):
    os.environ.update(FOW_TACTICAL32='tactical', FOW_STREAMED_SEARCH='0',
                      FOW_PRIOR_MODEL=str(ROOT/p['frozenExperiment']/'model'),
                      FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_PYTHON=str(ROOT/p['modelPython']), OMP_NUM_THREADS='1',
                      OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')


def compare(game, seats, moves, seed, dest, fixed=False):
    case = {'postDecisionClocks':game.clocks.copy()}
    case['postDecisionClocks'][1] += 2
    order = ['native','defense']
    random.Random(seed).shuffle(order)
    arms = {}
    for name in order:
        arms[name] = forks.continuation(game,seats,case,moves[name],seed,dest,name,fixed)
    a,b = arms['native'],arms['defense']
    assert a['probes']==b['probes'] and a['postDecisionClocks']==b['postDecisionClocks']
    for l,r in zip(a['snapshot'],b['snapshot'],strict=True):
        assert l['seq']==r['seq'] and l['workers']==r['workers']
    if fixed:
        assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and not a['outcome'].get('failedSide')
    shared.save(dest/'pair.json',dict(order=order,seed=seed,arms=arms))
    return {name:a['outcome'] for name,a in arms.items()}


def example(p):
    with gzip.open(ROOT/p['example']) as f:
        replay=json.load(f)
    frames=replay['frames']
    assert frames[-1]['move']=='f6e5' and len(frames)==13
    case=dict(side='black',prefix=frames[:-1],ply=11,postDecisionClocks=frames[-1]['clocks'],
              expert='b8c6',native='f6e5',futureSeeds=[p['qualificationSeed']])
    return case


def qualify(p,dest):
    case=example(p)
    with ExitStack() as scope:
        _,_,reference=forks.replay_private_prefix(p,case,ROOT/p['frozenExperiment']/'brain',4,scope)
    with ExitStack() as scope:
        g,seats,rows=forks.replay_private_prefix(p,case,ROOT/p['output']/'brain',4,scope)
        assert rows==reference
        evidence=forks.lab(seats[1].workers[0],f"LABBLACK f6e5 {p['qualificationSeed']} 5")
        risks=evidence['riskByMove']
        assert evidence['panel']==10 and risks['f6e5']==1 and risks['b8c6']==0
        assert sum(n==0 for n in risks.values())==7 and 'tested' in evidence
        compare(g,seats,dict(native='b8c6',defense='b8c6'),p['qualificationSeed'],dest,True)
        return dict(example=evidence,parity=True,identicalContinuation=True)


def illustration(p,dest):
    case=example(p)
    case['futureSeeds']=[p['illustrationSeed']]
    with ExitStack() as scope:
        g,seats,receipts=forks.replay_private_prefix(p,case,ROOT/p['output']/'brain',0,scope)
        # These archived clocks already include the original decision. Measure and
        # charge the additional probe to both branches before forcing either move.
        start=time.monotonic()
        probe=forks.lab(seats[1].workers[0],f"LABBLACK f6e5 {p['illustrationSeed']} 1")
        g.clocks[1]-=time.monotonic()-start
        outcomes=compare(g,seats,dict(native='f6e5',defense='b8c6'),p['illustrationSeed']+4,dest)
        return dict(example=True,probe=probe,liveNative=receipts[-1]['choice'],outcomes=outcomes)


def run_origin(p,i,dest):
    origin=p['origins'][i]
    seed,opening=origin['seed'],origin['opening']
    game=live.Game()
    probes=Counter()
    charged=0.
    with ExitStack() as scope:
        seats=[]
        for side,color in enumerate('wb'):
            args=SimpleNamespace(brain=str(ROOT/p['output']/'brain'),engine=str(ROOT/p['stockfish']),
                                 seed=seed+1000000*side,rounds=0,role='candidate',laboratory=True,metrics=None)
            seat=live.Seat(live.CONTROL,args,color)
            scope.callback(seat.close)
            seats.append(seat)
        while not (outcome:=live.end(game)):
            ply=len(game.trace)
            if ply<len(opening):
                assert seats[game.seat].gen.send('prefix '+opening[ply]) is None
            row,outcome=live.decide(game,seats)
            if outcome:
                break
            if ply<len(opening):
                assert row['move']==opening[ply] and row['decisionSource']=='prefix'
            if (game.seat==1 and 5<=ply<=79 and game.clocks[1]>=12 and row['decisionSource']=='search'
                    and all(seat.context is not None for seat in seats)):
                start=time.monotonic()
                probe=forks.lab(seats[1].workers[0],f"LABBLACK {row['move']} {seed+17*ply} 1")
                elapsed=time.monotonic()-start
                charged+=elapsed
                game.clocks[1]-=elapsed
                probes[probe['status']]+=1
                row['defenseProbe']=dict(**probe,seconds=elapsed)
                if game.clocks[1]<=0:
                    game.clocks[1]=0.
                    outcome=game.forfeit('Time forfeit')
                    break
                if probe['status']=='switch':
                    moves=dict(native=row['move'],defense=probe['alternative'])
                    assert moves['defense']!=moves['native']
                    assert probe['riskByMove'][moves['defense']]==0
                    assert moves['defense'] in {m.uci() for m in live.referee.fow_moves(game.board)}
                    shared.save(dest/'choice.json',dict(ply=ply,decision=row,moves=moves,
                                clockBefore=game.frames[-1]['clocks'],chargedClocks=game.clocks,origin=origin))
                    live.log_game(dest,'prefix',game,dict(reason='decision selected',result='*'))
                    outcomes=compare(game,seats,moves,seed+2000000,dest)
                    return dict(index=i,seed=seed,enrolled=True,ply=ply,moves=moves,probes=probes,
                                seconds=charged,outcomes=outcomes)
            outcome=live.commit(game,row)
            if outcome:
                break
        assert outcome
        live.log_game(dest,'unforked',game,outcome)
        forks.audit_frames(dict(frames=game.frames,**outcome),800)
        return dict(index=i,seed=seed,enrolled=False,plies=len(game.trace),probes=probes,
                    seconds=charged,outcome=outcome)


def summary(rows,p):
    def points(outcome):
        return {'0-1':1.,'1/2-1/2':.5,'1-0':0.}[outcome['result']]
    pairs=[]; forfeits=[]; transitions=Counter()
    for row in rows:
        outcomes=row['outcomes'] if row['enrolled'] else {'unforked':row['outcome']}
        forfeits.extend((row['index'],tag,v['failedSide']) for tag,v in outcomes.items() if v.get('failedSide'))
        if row['enrolled']:
            old,new=(points(outcomes[k]) for k in ('native','defense'))
            pairs.append((old,new))
            transitions[f'{old:g} to {new:g}']+=1
    deltas=[b-a for a,b in pairs]
    n=len(deltas)
    rng=random.Random(p['bootstrapSeed'])
    interval=None
    if n:
        boot=sorted(statistics.mean(rng.choices(deltas,k=n)) for _ in range(10000))
        interval=[boot[249],boot[9749]]
    return dict(origins=len(rows),pairedDecisions=n,original=sum(a for a,b in pairs),
                defense=sum(b for a,b in pairs),improved=sum(d>0 for d in deltas),
                worsened=sum(d<0 for d in deltas),same=deltas.count(0.),transitions=transitions,
                paired95=interval,forfeits=forfeits,
                qualifyForBlackMatch=bool(n>=16 and interval[0]>0 and not forfeits))


def main(plan,path,out):
    assert forks.state()==1
    for k,v in (plan['remoteHashes']|plan['hashes']).items():
        assert shared.sha(ROOT/k)==v,k
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    build(ROOT/plan['laboratory'],out)
    shared.save(out/'build.json',dict(binary=shared.sha(out/'brain'),sources={f.name:shared.sha(f) for f in (out/'sources').iterdir()}))
    allocation=shared.hardware(plan['resources'],len(plan['origins']))
    lanes=shared.bounded.LANES=allocation['lanes']
    shared.save(out/'allocation.json',allocation)
    for stage,indices in [('qualification',[0]),('illustration',[0]),('forks',range(len(plan['origins'])))]:
        def worker(index,lane):
            dest=out/stage/str(index)
            dest.mkdir(parents=True,exist_ok=False)
            rec=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,stage,str(index)],
                                          dest/'worker',lane,timeout=3600)
            if rec['returncode']:
                raise RuntimeError((dest/'worker/stderr.txt').read_text()[-2000:])
            return dict(ok=True,row=forks.read(dest/'receipt.json'))
        def publish(item):
            with (out/(stage+'-closed.jsonl')).open('a') as f:
                print(json.dumps(item),file=f)
        rows=shared.schedule(indices,lanes,worker,publish)
        if any(not r['ok'] for r in rows) or len(rows)!=len(indices):
            shared.save(out/'failure.json',dict(stage=stage,errors=[r for r in rows if not r['ok']]))
            raise RuntimeError('incomplete '+stage)
        if stage=='forks':
            assert sorted(r['row']['index'] for r in rows)==list(indices)
            result=summary([r['row'] for r in rows],plan)
            shared.save(out/'result.json',result)
            print(json.dumps(result),flush=True)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=forks.read(path)
    out=ROOT/p['output']
    if len(sys.argv)==2:
        with forks.compute_slot(p['id']):
            main(p,path,out)
    else:
        stage,i=sys.argv[2],int(sys.argv[3])
        assert stage in ('qualification','illustration','forks')
        dest=out/stage/str(i)
        configure(p)
        if stage=='qualification':
            result=qualify(p,dest)
        elif stage=='illustration':
            result=illustration(p,dest)
        else:
            result=run_origin(p,i,dest)
        shared.save(dest/'receipt.json',result)
