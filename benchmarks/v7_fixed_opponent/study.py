"""Test contingent best responses on already played, matched v7 continuations."""
from collections import defaultdict
from contextlib import closing
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_committed_defender import study as native
from research.sampled_solver.finite import Game

ROOT=native.ROOT
HERE=Path(__file__).resolve().parent
ID='local-v7-fixed-opponent-plans-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
SOURCE=ROOT/'results/sketch5-v7-target-response-forks-2026-11-27-v1'
ARMS=('ordinary','nativeBest','projectedRoot','projectedBest')


def register():
    old=json.loads(native.PLAN.read_bytes())
    source=json.loads((SOURCE/'protocol.json').read_bytes())
    assert source['release']==native.digest(native.fixtures.ZIP) and source['clock']==[180,2]
    candidates=defaultdict(dict)
    for origin in source['origins']:
        if origin['split']!='development':continue
        folder=SOURCE/'forks'/str(origin['index'])
        files=['choice-before-outcome.json','prefix.json.gz','pair-0.json','pair-1.json','receipt.json']
        if not all((folder/f).is_file() for f in files):continue
        choices=json.loads((folder/files[0]).read_bytes())
        if choices['enrolled']:
            assert all(choices[k]==origin[k] for k in ('index','block','side','turn','split'))
            candidates[origin['block']][origin['side']]=origin
    complete=[b for b,v in candidates.items() if set(v)=={0,1}]
    complete.sort(key=lambda b:hashlib.sha256(f'full-private-plan/{b}'.encode()).digest())
    assert len(complete)>=16
    cases=[candidates[b][s] for b in complete[:16] for s in (0,1)]
    files=[Path(__file__).resolve(),HERE/'tree.hpp',native.HERE/'response.hpp',native.PLAN,
           ROOT/'research/sampled_solver/finite.py',SOURCE/'protocol.json',native.calibration.OUT]
    for case in cases:
        folder=SOURCE/'forks'/str(case['index'])
        files.extend(folder/f for f in ('choice-before-outcome.json','prefix.json.gz','pair-0.json','pair-1.json','receipt.json'))
    pins=old['pins']|{str(f.relative_to(ROOT)):native.digest(f) for f in files}
    native.write(PLAN,dict(id=ID,cases=cases,pins=pins,brain=old['brain'],engine=old['engine'],model=old['model'],
        rate=json.loads(native.calibration.OUT.read_bytes())['hardRate'],seed=3581000001,bootstrap=3581200001,rounds=32,
        experiment='On 16 complete development opening blocks, two seats per block, compare four private selectors over the same two already-priced moves. Use 32 fixed rounds of Mac native search on the acting seat’s historical observations, past own moves and bank with independent replay seeds. Export only the ensuing private tree. Leaf scores, sampled roots, tree topology and time investment are identical for the three post-search selectors. The ordinary control picks the recorded Linux v7 action. The native-best arm computes the exact future private best response to the modeled native defender mixture. The projected-root arm uses the empirically calibrated v7 commit projection at every opponent information set but leaves all future own moves at their native probabilities. The projected-best arm uses that same defender with an exactly optimized future move at each of our private information sets. It must pick one action across indistinguishable worlds. Out-of-tree leaves retain the same evaluations. Selection compares the two offered root moves and keeps the ordinary move on ties or unsupported replays.',
        gate='Seal all 32 choices, diagnostics and tree hashes before joining any terminal outcomes. Measure what was actually earned in both future Linux continuation streams (ordinary v7 plays the tail in each). The diagnostic grades the root choice, not on-policy sustained specialist play. Require eight switches, strictly positive lower 95% opening-paired bound and at least +.05 points per evaluated game versus the ordinary choice, and higher points than both controls, before building a live whole-game version. No held-out target-collector positions, new matches, tuning or rerolls. An operational error stops the study.'))


def build():
    src=OUT/'source';src.mkdir()
    with ZipFile(native.fixtures.ZIP) as release:
        for member in release.namelist():
            path=Path(member)
            if path.parent==Path('native') and path.suffix in ('.hpp','.cpp','.inc'):
                with release.open(member) as old,(src/path.name).open('xb') as new:
                    shutil.copyfileobj(old,new)
    shutil.copyfile(native.HERE/'response.hpp',src/'support.hpp')
    shutil.copyfile(HERE/'tree.hpp',src/'fixed_tree.hpp')
    path=src/'brain.cpp'
    code=native.replace(path.read_text(),'using namespace obscuro;',
                        '#include "support.hpp"\n#include "fixed_tree.hpp"\nusing namespace obscuro;')
    marker='        while(std::getline(std::cin,line)){'
    code=native.replace(code,marker,marker+'''
            if(line=="LABFIXEDTREE"){
                if(!bot||empty) throw std::logic_error("No private search available");
                fixed_opponent::describe(*bot,std::cout);continue;
            }''')
    path.write_text(code)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',path,'-o',OUT/'brain'],check=True)


def project(p,updated,rate):
    order=sorted(range(len(p)),key=p.__getitem__,reverse=True)
    if not updated or len(p)<2 or p[order[0]]-p[order[1]]<=1e-12 or p[order[0]]>=1-1e-12:
        return p
    q=[0.]*len(p)
    for i in order[1:3]:q[i]=(1-rate)*p[i]
    q[order[0]]=1-sum(q)
    return q


def price(tree,moves,rate):
    game=Game(tree)
    side=tree['perspective'];sign=1 if side else -1
    root_ids={str(game.nodes[n]['info']) for n in game.roots}
    assert len(root_ids)==1
    root_id=root_ids.pop()
    owner,keys=game.infos[root_id]
    assert owner==side and all(m in keys for m in moves)
    profile=game.saved_profile()
    modeled=profile.copy()
    for info,(seat,_) in game.infos.items():
        if seat!=side:
            members=game.members[info]
            updates=game.nodes[members[0]].get('updates',1)
            assert all(game.nodes[n].get('updates',1)==updates for n in members)
            modeled[info]=project(profile[info],updates,rate)
    def conditional(policy):
        values=[]
        for move in moves:
            forced=policy|{root_id:[float(k==move) for k in keys]}
            values.append(sign*game.value(forced))
        return values
    def response(fixed):
        _,policy=game.best_response(fixed,side)
        return conditional(policy)
    scores=dict(nativeBest=response(profile),projectedRoot=conditional(modeled),projectedBest=response(modeled))
    # Each own history below distinct root actions remembers which action led to it.
    assert all(b>=a-1e-8 for a,b in zip(scores['projectedRoot'],scores['projectedBest'],strict=True))
    return scores


def verify_information_sets():
    # The attacker can profit after an offer if the opponent usually accepts.
    # Two equipayoff guesses at the next turn become distinguishable only
    # in the "reveal" variant. The first world has probability .65.
    for side in (True,False):
        for reveal in (False,True):
            nodes={}
            sign=1 if side else -1
            def leaf(gain):
                key=len(nodes);nodes[key]=dict(children=[],whiteValue=sign*gain);return key
            def decision(info,owner,keys,probabilities,children):
                key=len(nodes);nodes[key]=dict(info=info,owner=owner,keys=keys,probabilities=probabilities,
                                               children=children,updates=3);return key
            roots=[]
            for world in (0,1):
                guess=decision(2+int(reveal)*world,side,['left','right'],[.5,.5],
                    [leaf(1 if world==0 else -1),leaf(-1 if world==0 else 1)])
                reply=decision(1,not side,['block','accept'],[.25,.75],[leaf(-.8),guess])
                roots.append(decision(0,side,['ordinary','offer'],[.5,.5],[leaf(.1),reply]))
            tree=dict(nodes=nodes,roots=roots,weights=[.65,.35],perspective=side)
            values=price(tree,['ordinary','offer'],.8)
            expected=dict(nativeBest=.55 if reveal else .025,projectedRoot=-.04,projectedBest=.91 if reveal else .245)
            assert all(math.isclose(values[k][0],.1,abs_tol=1e-10) and
                       math.isclose(values[k][1],v,abs_tol=1e-10) for k,v in expected.items())


def forecast(p,case):
    folder=SOURCE/'forks'/str(case['index'])
    options=json.loads((folder/'choice-before-outcome.json').read_bytes())
    moves=[options['native'],options['alternative']]
    with gzip.open(folder/'prefix.json.gz','rt') as f:frames=json.load(f)['frames']
    side=case['side'];seat=('white','black')[side]
    assert len(frames)==2*(case['turn']-1)+side+1
    turns=[(frames[i-1]['move'] if i>=2 else '-',[f[seat] for f in frames[max(0,i-1):i+1]],frames[i]['clocks'][side])
           for i in range(side,len(frames),2)]
    seed=p['seed']+2048*case['index']
    args=SimpleNamespace(brain=str(OUT/'brain'),engine=str(ROOT/p['engine']),seed=seed,rounds=p['rounds'])
    result=dict(index=case['index'],block=case['block'],side=side,moves=moves,selected={k:0 for k in ARMS})
    with closing(native.Worker(args,'candidate',seat[0])) as worker:
        for seq,(previous,views,bank) in enumerate(turns,1):
            end=time.monotonic()+180
            worker.send(native.wire(seq,previous,'-',bank,end,views))
            row=worker.read(end+3);assert row and row['seq']==seq
        if row['choice']=='-':return result|dict(status='private search unavailable')
        worker.send(b'LABFIXEDTREE\n')
        tree=worker.read(time.monotonic()+180)
        assert tree is not None
    if not tree['roots']:return result|dict(status='no positive private reach')
    assert tree['perspective']==(side==0)
    scores=price(tree,moves,p['rate'])
    for arm,values in scores.items():result['selected'][arm]=int(values[1]>values[0]+1e-9)
    graph=OUT/f"tree-{case['index']}.json.gz"
    with graph.open('xb') as f:f.write(gzip.compress(json.dumps(tree,separators=(',',':')).encode(),mtime=0))
    return result|dict(status='scored',scores=scores,nodes=len(tree['nodes']),rootPaths=len(tree['roots']),
                tree=native.digest(graph),reconstructedChoice=row['choice'])


def points(result,side):
    assert result in ('1-0','0-1','1/2-1/2')
    return .5 if result=='1/2-1/2' else int(result==('1-0','0-1')[side])


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(native.digest(ROOT/k)==v for k,v in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        verify_information_sets()
        build()
        env=native.scorer_env(ROOT,sys.executable)|dict(FOW_PRIOR_MODEL=str(ROOT/p['model']),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
        os.environ.update(env)
        parity={s:native.check_native(s,[(ROOT/p['brain'],ROOT/p['engine'],env),(OUT/'brain',ROOT/p['engine'],env)])
                for s in ('white','black')}
        native.write(OUT/'parity.json',dict(brain=native.digest(OUT/'brain'),cases=parity))
        decisions=[]
        for case in p['cases']:
            row=forecast(p,case)
            native.write(OUT/f"decision-{case['index']}.json",row)
            decisions.append(row)
        seal=OUT/'sealed.json';native.write(seal,decisions)
        ledger=[]
        for row,case in zip(json.loads(seal.read_bytes()),p['cases'],strict=True):
            assert row['index']==case['index']
            folder=SOURCE/'forks'/str(row['index'])
            receipt=json.loads((folder/'receipt.json').read_bytes())
            assert receipt['split']=='development' and [receipt[k] for k in ('native','alternative')]==row['moves']
            for stream,seed in enumerate(case['futureSeeds']):
                pair=json.loads((folder/f'pair-{stream}.json').read_bytes())
                rep=receipt['replicates'][stream]
                assert rep['seed']==seed
                pay=[]
                for arm in ('native','alternative'):
                    o=pair[arm]['outcome']
                    assert o==rep['outcomes'][arm] and not o['failedSide']
                    pay.append(points(o['result'],case['side']))
                ledger.append(dict(block=row['block'],side=row['side'],index=row['index'],stream=stream,
                    points={arm:pay[choice] for arm,choice in row['selected'].items()}))
        native.write(OUT/'ledger.json',ledger)
        totals={arm:sum(r['points'][arm] for r in ledger) for arm in ARMS}
        by_block=defaultdict(list)
        for r in ledger:by_block[r['block']].append(r['points']['projectedBest']-r['points']['ordinary'])
        assert len(by_block)==16 and all(len(v)==4 for v in by_block.values())
        diffs=list(map(mean,by_block.values()));rng=random.Random(p['bootstrap'])
        boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
        switches=sum(r['selected']['projectedBest'] for r in decisions)
        native.write(OUT/'result.json',dict(points=totals,continuations=len(ledger),origins=len(decisions),switches=switches,
            supported=sum(r['status']=='scored' for r in decisions),pairedGain=mean(diffs),paired95=[boot[249],boot[9749]],
            byColor={s:{a:sum(r['points'][a] for r in ledger if r['side']==i) for a in ARMS} for i,s in enumerate(('white','black'))},
            qualifies=switches>=8 and mean(diffs)>=.05 and boot[249]>0 and
            totals['projectedBest']>max(totals[a] for a in ('nativeBest','projectedRoot')),sealed=native.digest(seal)))
    except BaseException as exc:
        native.write(OUT/'failure.json',dict(error=repr(exc)));raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:register()
    elif not sys.argv[1:]:
        with native.compute_slot(ID):run()
    else:raise SystemExit('use register or no arguments')
