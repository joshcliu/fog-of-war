"""Search every second move after the privately identifiable 1.Nc3 d5."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import random
import statistics
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, scorer_env, write
from benchmarks.v7_opening_best_response.policy import OpeningPolicy
from benchmarks.v7_opening_best_response.study import compete

ID = 'local-v7-white-hidden-knight-continuations-2026-11-27-v1'
PLANS = ROOT/'benchmarks/plans'
NATIVE = 'native'


def partitions():
    b=referee.FowBoard()
    initial=referee.observation(b,True)
    views={}
    for first in referee.fow_moves(b):
        b.push(first)
        replies={}
        for second in referee.fow_moves(b):
            b.push(second)
            replies[second.uci()]=(referee.observation(b,True),referee.observation(b,False))
            b.pop()
        views[first.uci()]=replies
        b.pop()
    d5_white,d5_black=views['b1c3']['d7d5']
    inferred=[m for m,(v,_) in views['b1c3'].items() if v==d5_white]
    compatible=sorted(m for m,h in views.items() if h['d7d5'][1]==d5_black)
    assert inferred==['d7d5'] and len(compatible)==14
    lookup=OpeningPolicy('white',{}, {})
    lookup.choose([initial],'-',1,'-',None)
    first_key=lookup.state.hex()
    b.push_uci('b1c3')
    intermediate=referee.observation(b,True)
    b.push_uci('d7d5')
    lookup.choose([intermediate, d5_white],'b1c3',2,'-',None)
    return dict(initialKey=first_key,secondKey=lookup.state.hex(),knownBlackMoves=inferred,
                compatibleWhiteMoves=compatible,legal=sorted(m.uci() for m in referee.fow_moves(b)))


def register():
    parent=PLANS/'local-v7-natural-opening-best-response-2026-11-27-v1.json'
    base=json.loads(parent.read_bytes())
    evidence=ROOT/base['output']/'replay-review.json'
    coverage=json.loads((ROOT/base['output']/'training-64.json').read_bytes())[0]
    partition=partitions()
    assert 'b1c3' not in coverage[partition['initialKey']] and len(partition['legal'])==22
    p={k:base[k] for k in ('reader','engine','brain','model')}
    p.update(id=ID,output='results/'+ID,**partition,screenSeeds=4,selectionSeeds=8,testSeeds=24,
        screenStart=3402400001,selectionStart=3404400001,testStart=3406400001,
        seedStride=2048,orderSeed=3408700001,bootstrapSeed=3408800001,
        hypothesis='The same d5 move that reveals e4/d4/c4 to Black after it moves leaves 14 White first moves indistinguishable after Nc3. White can identify d5 uniquely. Nc3 never entered the earlier table search. Test whether a private second move chosen by terminal returns against actual v7 makes this asymmetry useful.',
        design='White starts from the normal board with c3 knight development. Use the digest of its own views and actual first move to recognize d5. On every other second-turn observation play ordinary v7. Four shared game seeds compare each of the 22 legal second moves and the normal continuation, for 92 full games. Freeze six explicit finalists by training points, breaking ties lexicographically. Use eight new common seeds for the six finalists and the ordinary response after Nc3, 56 games. Among finalists that at least tie the ordinary continuation in the first stage and beat it by at least one point total in the second, choose the best second-stage score, then first-stage score and lexical tie-break. Otherwise freeze ordinary Nc3. Validate the exact private table on 24 fresh seed blocks with four White policies: ordinary v7, Nf3 with ordinary continuation, Nc3 with ordinary continuation and the frozen Nc3 table. Every opponent is frozen-source v7 playing freely throughout. Keep the same seed and 180+2 in all arms of a block. Confirm Black returns the same first move across all branches of each fixed-work block with identical initial private input. Log any exception. Never substitute the actual Black move for the observation during lookup. Randomize arm order. Never fit to the 96 validation outcomes.',
        evaluation='White-only local development. Report point totals, W/D/L, uses and changes, and paired seed-block intervals against ordinary and Nc3 alone. Both gains must be positive with strictly positive paired 95% lower bounds, the candidate must score >=60% against v7, and at least eight games must activate a changed second move for timing qualification. The Nf3 arm helps interpret the result but does not isolate visibility from square geometry. None of these games constitutes color-balanced specialist qualification.',
        resources='Four-round v7 source build on the Mac. Two local game lanes under the local compute lock. Every move charged to the real 180+2 clock. No forfeits or worker failures permitted. Archive every trajectory, plan, hash, frozen table and failure. No seed rerolls.')
    pins=[parent,evidence,ROOT/base['output']/'opening-sights.json',ROOT/base['output']/'training-64.json',
          Path(__file__),ROOT/'benchmarks/v7_opening_best_response/study.py',ROOT/'benchmarks/v7_opening_best_response/policy.py',
          ROOT/'benchmarks/v6_live_forks/family.py',ROOT/'benchmarks/v6_live_forks/controller.py',
          ROOT/'benchmarks/v5_deadline_reserve/player.py',ROOT/'vendor/mit-starter/referee.py',
          ROOT/p['brain'],ROOT/p['reader'],ROOT/p['engine'],*list((ROOT/p['model']).glob('*.npz'))]
    p['pins']={str(f.resolve().relative_to(ROOT)):digest(f) for f in pins}
    write(PLANS/(ID+'.json'),p)


def stage(p,dest,pool,name,policies,count,start):
    folder=dest/name
    folder.mkdir()
    rows=[]
    for block in range(count):
        names=list(policies)
        random.Random(p['orderSeed']+start+block).shuffle(names)
        seed=start+block*p['seedStride']
        replies=set()
        for j in range(0,len(names),2):
            pending={}
            for arm in names[j:j+2]:
                actor=OpeningPolicy('white',{},policies[arm])
                pending[arm]=pool.submit(compete,p,0,seed,actor,folder/f'{block}-{arm}')
            for arm,job in pending.items():
                row=job.result()
                with gzip.open(folder/f'{block}-{arm}'/'game.json.gz','rt') as stream:
                    frames=json.load(stream)['frames']
                assert len(frames)>=4
                if p['initialKey'] in policies[arm]:
                    assert frames[1]['move']==policies[arm][p['initialKey']]
                replies.add((frames[1]['black'],frames[2]['move']))
                rows.append(dict(block=block,arm=arm,points=row['points'],result=row['result'],
                                 whiteFirst=frames[1]['move'],blackFirst=frames[2]['move'],
                                 whiteSecond=frames[3]['move'],activated=any(
                                     turn==2 and key==p['secondKey'] and actual!=native
                                     for turn,key,native,actual in row['openingDecisions'])))
        if len(replies)!=1:
            raise RuntimeError(f'Black first reply differed on matched private inputs at {name}/{block}: {replies}')
        print(name,block+1,'of',count,flush=True)
    write(folder/'closed.json',rows)
    return rows


def points(rows):
    totals=Counter()
    for row in rows:
        totals[row['arm']]+=row['points']
    return totals


def score_test(p,rows):
    by_arm=defaultdict(dict)
    for r in rows:
        by_arm[r['arm']][r['block']]=r['points']
    gains={}
    for other in ('ordinary','Nc3','Nf3'):
        deltas=[by_arm['candidate'][i]-by_arm[other][i] for i in range(p['testSeeds'])]
        rng=random.Random(p['bootstrapSeed'])
        boot=sorted(statistics.mean(rng.choices(deltas,k=len(deltas))) for _ in range(5000))
        gains[other]=dict(mean=statistics.mean(deltas),seedPaired95=[boot[124],boot[4874]])
    activated=sum(r['activated'] for r in rows if r['arm']=='candidate')
    totals=points(rows)
    return dict(points=totals,wdl={a:[list(v.values()).count(n) for n in (1.,.5,0.)] for a,v in by_arm.items()},
                gains=gains,changedSecond=activated,forfeits=0,
                qualifies=totals['candidate']>=.6*p['testSeeds'] and activated>=8 and
                all(gains[a]['seedPaired95'][0]>0 for a in ('ordinary','Nc3')))


def run(p):
    assert all(digest(ROOT/k)==h for k,h in p['pins'].items())
    assert all(p[k]==v for k,v in partitions().items())
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT,sys.executable),FOGITOS_TARGET_ACTOR='1',FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    knight={p['initialKey']:'b1c3'}
    policies={a:knight|{p['secondKey']:a} for a in p['legal']}
    policies[NATIVE]=knight
    with ThreadPoolExecutor(max_workers=2) as pool:
        screen=points(stage(p,out,pool,'screen',policies,p['screenSeeds'],p['screenStart']))
        finalists=sorted(p['legal'], key=lambda a:(-screen[a],a))[:6]
        write(out/'finalists.json',dict(finalists=finalists,points=screen))
        finalists.append(NATIVE)
        selection=points(stage(p,out,pool,'selection',{a:policies[a] for a in finalists},
                               p['selectionSeeds'],p['selectionStart']))
        eligible=[a for a in finalists if a!=NATIVE and screen[a]>=screen[NATIVE] and selection[a]>=selection[NATIVE]+1]
        winner=min(eligible,key=lambda a:(-selection[a],-screen[a],a)) if eligible else NATIVE
        write(out/'policy.json',dict(white=policies[winner],black={}))
        hash_=digest(out/'policy.json')
        write(out/'frozen.json',dict(second=winner,sha256=hash_,selectionPoints=selection))
        assessed=json.loads((out/'policy.json').read_bytes())['white']
        competitors=dict(candidate=assessed,ordinary={},Nc3=knight,Nf3={p['initialKey']:'g1f3'})
        rows=stage(p,out,pool,'test',competitors,p['testSeeds'],p['testStart'])
    assert digest(out/'policy.json')==hash_
    write(out/'result.json',dict(summary=score_test(p,rows),second=winner,sha256=hash_,games=rows))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    else:
        p=json.loads((PLANS/(ID+'.json')).read_bytes())
        with compute_slot(ID):
            run(p)
