"""Learn offline against the target's executable; evaluate a frozen private opening table."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v6_live_forks.controller import make_controller, replace
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_opening_best_response.policy import OpeningPolicy,freeze


def controller():
    source=Path(live.player.__file__).read_text()
    marker="            actual='-' if prefix"
    source=replace(source,marker,'''            if not prefix:
                choice=args.planner.choose(views,actual,seq,choice,info.get('targetMenu') if source=='search' else None)
'''+marker)
    return make_controller(source)


def compete(p,side,seed,planner,dest):
    dest.mkdir(parents=True,exist_ok=False)
    game=live.Game()
    with ExitStack() as scope:
        seats=[]
        for idx,color in enumerate(('white','black')):
            focal=idx==side
            args=SimpleNamespace(brain=str(ROOT/p['reader' if focal else 'brain']),engine=str(ROOT/p['engine']),
                seed=seed+1000000*idx,role='candidate',rounds=4,laboratory=False,planner=planner)
            seat=live.Seat(controller() if focal else live.CONTROL,args,color[0])
            scope.callback(seat.close);seats.append(seat)
        result=live.play(game,seats)
    assert result and result.get('result') in ('1-0','0-1','1/2-1/2')
    live.log_game(dest,'game',game,result)
    audit_frames(dict(frames=game.frames,**result),800)
    score=.5 if result['result']=='1/2-1/2' else float(result['result']==('1-0','0-1')[side])
    summary=dict(seed=seed,side=side,points=score,result=result,plies=len(game.trace),
                 openingDecisions=planner.decisions,changed=sum(a!=b for _,_,a,b in planner.decisions))
    write(dest/'receipt.json',summary)
    if result.get('failedSide'):
        raise RuntimeError('worker or clock failure; see '+str(dest))
    return summary


def evaluate(rows,p):
    assert len(rows)==p['testSeeds']*4
    points={};wdl={};colors={};switches={};deltas=[]
    for arm in ('native','candidate'):
        group=[r for r in rows if r['arm']==arm]
        values=[r['points'] for r in group]
        points[arm]=sum(values)
        wdl[arm]=[values.count(x) for x in (1,.5,0)]
        colors[arm]={s:sum(r['points'] for r in group if r['side']==i) for i,s in enumerate(('white','black'))}
        switches[arm]=sum(bool(r['changed']) for r in group)
    for i in range(p['testSeeds']):
        group=[r for r in rows if r['block']==i]
        assert len({(r['arm'],r['side']) for r in group})==4
        deltas.append(sum(r['points']*(1 if r['arm']=='candidate' else -1) for r in group)/2)
    rng=random.Random(p['bootstrapSeed'])
    boot=sorted(sum(rng.choices(deltas,k=len(deltas)))/len(deltas) for _ in range(5000))
    return dict(gamesPerArm=2*p['testSeeds'],points=points,wdl=wdl,colorPoints=colors,
                gamesWithSwitch=switches,pairedSeed95=[boot[124],boot[4874]],difference=sum(deltas)/len(deltas),
                qualifies=points['candidate']>=.60*(2*p['testSeeds']) and boot[124]>0 and switches['candidate']>=8)


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',FOGITOS_TARGET_ACTOR='1')
    dest=ROOT/p['output'];dest.mkdir(exist_ok=False)
    trees=[{},{}]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(p['trainingSeeds']):
            plans=[OpeningPolicy(s,t) for s,t in zip(('white','black'),trees,strict=True)]
            jobs=[pool.submit(compete,p,c,p['trainStart']+2048*i,plans[c],dest/'train'/f'{i}-{c}') for c in range(2)]
            for a,j in zip(plans,jobs,strict=True):
                a.update(j.result()['points'])
            if (i+1)%16==0:
                write(dest/f'training-{i+1}.json',trees)
                print(i+1,'of',p['trainingSeeds'],'training seed pairs',flush=True)
        frozen=[freeze(t) for t in trees]
        write(dest/'policy.json',dict(white=frozen[0],black=frozen[1]))
        checksum=digest(dest/'policy.json')
        write(dest/'frozen.json',dict(sha256=checksum,informationSets=[len(t) for t in frozen]))
        results=[]
        for i in range(p['testSeeds']):
            order=['candidate','native'];random.Random(p['orderSeed']+i).shuffle(order)
            for arm in order:
                jobs=[]
                for c,side in enumerate(('white','black')):
                    actor=OpeningPolicy(side,{},frozen[c] if arm=='candidate' else {})
                    jobs.append(pool.submit(compete,p,c,p['testStart']+2048*i,actor,dest/'test'/f'{i}-{arm}-{c}'))
                results.extend(j.result()|dict(arm=arm,block=i) for j in jobs)
            if (i+1)%8==0:print(i+1,'of',p['testSeeds'],'closed test blocks',flush=True)
    assert digest(dest/'policy.json')==checksum
    write(dest/'result.json',{'assessment':evaluate(results,p),'games':results,'sha256':checksum})


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(p['id']):run(p)
