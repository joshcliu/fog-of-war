"""Private move selection followed by crossed, fixed-work v7 terminal continuations."""
from collections import Counter
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import random
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.v7_alias_attack.local_check import ROOT, Worker, compute_slot, digest, private_turns, scorer_env, wire, write
from benchmarks.v7_shadow_reply.forecast import Queries, reconstruct
from benchmarks.v7_shadow_reply.study import frames, private_inputs
from benchmarks.v7_shadow_reply.selector import select


def find_switch(plan, spec, records, env):
    start, stop = plan['ownTurns']
    seat = spec['seat']
    rows = []
    seed = spec['prefixSeed'] + (1000000 if seat == 'black' else 0)
    args=SimpleNamespace(brain=str(ROOT/plan['reader']), engine=str(ROOT/plan['engine']), seed=seed, rounds=4)
    with patch.dict(os.environ,env | {'FOGITOS_TARGET_ACTOR':'1'}), closing(Worker(args,'candidate',seat[0])) as worker:
        queries=Queries(ROOT/plan['brain'],ROOT/plan['engine'],env,spec['shadowSeed'])
        for turn,(ply,own,views,bank) in enumerate(private_turns(records,seat,stop),1):
            deadline=time.monotonic()+bank
            worker.send(wire(turn,own,'-',bank,deadline,views))
            row=worker.read(deadline+5)
            assert row and row['seq']==turn
            if turn<start or 'targetMenu' not in row:
                continue
            observations, actions = private_inputs(records,seat,ply)
            paths = reconstruct(seat,observations,actions,plan['particles'],spec['shadowSeed']+ply)
            calls_before = queries.calls
            began=time.monotonic()
            decision=select(paths,seat,row['choice'],row['targetMenu'],plan['panel'],spec['shadowSeed']+1000+ply,queries)
            decision.update(ply=ply,turn=turn,queryAndPriceSeconds=time.monotonic()-began, v7Calls=queries.calls-calls_before)
            rows.append(decision)
            if decision['choice']!=row['choice']:
                return rows,decision
    return rows,None


def tails(p,spec,data,decision,dest):
    ply=decision['ply']
    order=['ordinary','choice']
    random.Random(spec['shadowSeed']).shuffle(order)
    traces=[]; results={}
    for arm in order:
        move=decision[arm]
        case=dict(side=spec['seat'],ply=ply,prefix=data[:ply+1],futureSeeds=[spec['prefixSeed']],
                  native=move,expert=move,postDecisionClocks=data[ply+1]['clocks'])
        with ExitStack() as scope:
            game,seats,trace=forks.replay_private_prefix(dict(stockfish=p['engine']),case,ROOT/p['brain'],4,scope)
            traces.append(trace)
            assert trace[-1]['choice']==decision['ordinary'], 'target-menu reader altered frozen source move'
            if len(traces)==2:
                assert traces[0]==traces[1],'native fixed-work receipts differ at matched origin'
            write(dest/(arm+'-prefix.json'),trace)
            assert not forks.live.commit(game,{'move':move}) and game.frames[-1]['clocks']==case['postDecisionClocks']
            outcome=forks.live.play(game,seats)
            assert outcome and not outcome.get('failedSide'),outcome
            forks.live.log_game(dest,arm,game,outcome)
            forks.audit_frames(dict(frames=game.frames,**outcome),800)
            results[arm]=outcome
    return results


def report(rows,p):
    groups={}; counts={a:Counter() for a in ('ordinary','choice')}; flips=Counter()
    switches=0
    for r in rows:
        swing=0
        if r['tails']:
            switches+=1
            pts={}
            for arm,o in r['tails'].items():
                pts[arm]=.5 if o['result']=='1/2-1/2' else int((o['result']=='1-0')==(r['seat']=='white'))
                counts[arm][{0:'L',.5:'D',1:'W'}[pts[arm]]]+=1
                counts[arm]['points']+=pts[arm]
            swing=pts['choice']-pts['ordinary']
            flips[str(swing)]+=1
        groups.setdefault(r['family'],[]).append(swing)
    assert len(rows)==len(p['test']) and all(len(x)==2 for x in groups.values())
    means=[sum(x)/2 for x in groups.values()]
    rng=random.Random(p['seed'])
    boot=sorted(sum(rng.choices(means,k=len(means)))/len(means) for _ in range(5000))
    gain=sum(means)/len(means)
    return dict(origins=len(rows),decisions=sum(r['scanned'] for r in rows),switched=switches,
        conditionalScores=counts,transitions=flips,allOriginGain=gain,opening95=[boot[124],boot[4874]],
        qualifiesForTimedTest=switches>=4 and gain>=.05 and boot[124]>0.)


def run(p):
    assert all(digest(ROOT/k)==h for k,h in p['pins'].items())
    env=scorer_env(ROOT,sys.executable) | {'FOW_PRIOR_MODEL':str(ROOT/p['model']),
        'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','FOGITOS_ALIAS_ATTACK':'0'}
    os.environ.update(env)
    root=ROOT/p['output'];root.mkdir(exist_ok=False)
    rows=[]
    for i,spec in enumerate(p['test']):
        dest=root/str(i);dest.mkdir()
        data=frames(spec['source'])
        examined,decision=find_switch(p,spec,data,env)
        write(dest/'selection.json',dict(examined=examined,decision=decision))
        outcomes=tails(p,spec,data,decision,dest) if decision else {}
        row={**spec,'scanned':len(examined),'decision':decision,'tails':outcomes}
        write(dest/'receipt.json',row);rows.append(row)
        print(i,spec['seat'],len(examined),outcomes,flush=True)
    write(root/'result.json',{'summary':report(rows,p),'origins':rows})


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(p['id']):
        run(p)
