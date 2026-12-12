"""Exact full-state oracle comparisons and predeclared fixed-work timing."""
import hashlib
import json
import math
import random
import statistics
import time
from unittest.mock import patch

from benchmarks.misty_counterfactual_repair import checks as oracle

OLD = 'equilibrium_pass_reach_weighted'
NEW = 'equilibrium_pass_reach_workspace_weighted'


def state(engine, infos):
    return dict(actions=oracle.snapshot(engine, infos), policy=oracle.policy(engine, infos),
                visits={str(i):engine.visits_get(i) for i in infos})


def bits(value):
    if isinstance(value, float): return value.hex()
    if isinstance(value, dict): return {str(k):bits(v) for k,v in value.items()}
    if isinstance(value, (tuple,list)): return [bits(v) for v in value]
    return value


def identical(first, second, infos):
    a,b=bits(state(first,infos)),bits(state(second,infos))
    assert a==b, 'Complete solver state differs'
    return hashlib.sha256(json.dumps(a,sort_keys=True).encode()).hexdigest()


def seed_strategies(engines, infos, seed):
    rng=random.Random(seed)
    for i,(_,keys) in sorted(infos.items()):
        for index,k in enumerate(keys):
            value=0. if (i+index)%3==0 else rng.random()
            for eng in engines:eng.seed_regret(i,k,value)


def baseline_fingerprint(seed):
    rows=[]
    for side in (False,True):
        roots=[oracle.toy(side,.3,.4,(1.,-1.),10),oracle.toy(side,.7,.4,(-.5,.75),11,True)]
        eng,ids,infos=oracle.instantiate(roots,seed+int(side))
        seed_strategies((eng,),infos,seed+int(side))
        for _ in range(100):getattr(eng,OLD)(ids+[ids[0]],side,[0.,.8,.2])
        rows.append(dict(side=side,state=bits(state(eng,infos))))
    return dict(passed=True,legacyMethods=oracle.parity(seed+10),currentReachMethod=rows)


def exact(plan):
    rows=[]
    for side in (False,True):
        for reverse in (False,True):
            for repeated in (False,True):
                seed=plan['exactSeed']+len(rows)
                roots=[oracle.toy(side,.3,.4,(1.,-1.),10),oracle.toy(side,.7,.4,(-.5,.75),11,reverse)]
                weights=[0.,.8] if reverse else [.2,.8]
                if reverse:roots.reverse();weights.reverse()
                one,ids,infos=oracle.instantiate(roots,seed)
                two,ids2,infos2=oracle.instantiate(roots,seed)
                assert ids==ids2 and infos==infos2
                if repeated:ids=ids+[ids[0]];weights=weights+[.31]
                seed_strategies((one,two),infos,seed)
                for _ in range(100):
                    getattr(one,OLD)(ids,side,weights);getattr(two,NEW)(ids,side,weights)
                    digest=identical(one,two,infos)
                rows.append(dict(seed=seed,perspective=side,reversed=reverse,repeatedRoot=repeated,
                                 passes=100,finalDigest=digest))
    # A shared child reached via two actions, two roots and repeated root IDs.
    # Evaluated nonterminal leaves are subsequently expanded in place.
    import fow_rust
    growth=[]
    for side in (False,True):
        seed=plan['exactSeed']+20+int(side)
        random_state=random.Random(seed).getstate()[1]
        engines=[fow_rust.EqEngine(list(random_state[:624]),random_state[624]) for _ in range(2)]
        infos={0:(side,[10,11]),1:(not side,[20,21]),2:(side,[30,31])}
        for eng in engines:
            a=eng.add_node(side,False,0.,0.,0)
            b=eng.add_node(not side,False,0.,0.,1)
            c=eng.add_node(side,False,.37,0.,2)
            d=eng.add_node(side,True,0.,-.61,3)
            eng.link_children(a,[10,11],[b,c]);eng.link_children(b,[20,21],[c,c])
        seed_strategies(engines,{i:infos[i] for i in (0,1)},seed)
        for phase in ('frontier','grown'):
            if phase=='grown':
                for eng in engines:
                    e=eng.add_node(not side,True,0.,.83,4)
                    eng.link_children(c,[30,31],[d,e])
            active={i:infos[i] for i in ((0,1) if phase=='frontier' else (0,1,2))}
            for _ in range(100):
                getattr(engines[0],OLD)([a,b,a],side,[.25,0.,.75])
                getattr(engines[1],NEW)([a,b,a],side,[.25,0.,.75])
                digest=identical(*engines,active)
            growth.append(dict(seed=seed,perspective=side,phase=phase,passes=100,finalDigest=digest))
    # Run the independent terminal-history oracle through the new native API.
    instantiate=oracle.instantiate
    class NewMethod:
        def __init__(self, engine):self.engine=engine
        def __getattr__(self,name):return getattr(self.engine,NEW if name==OLD else name)
    def alternate(*args,**kwargs):
        eng,ids,infos=instantiate(*args,**kwargs);return NewMethod(eng),ids,infos
    with patch.object(oracle,'instantiate',alternate):
        analytic=oracle.analytic_contracts()
        independent=oracle.native_oracle_checks(plan['oracleSeed'])
        convergence=[oracle.kuhn(plan['kuhnSeed']+i,plan['kuhnIterations'],i>=2,bool(i%2)) for i in range(4)]
    assert all(r['passed'] for r in convergence)
    return dict(passed=True,bitExact=rows,growthAndSharedNodes=growth,analytic=analytic,
                independent=independent,kuhn=convergence)


def tree(spec, seed):
    rng=random.Random(seed);labels={}
    def build(world,path):
        if len(path)==spec['depth']:return oracle.Node(value=rng.uniform(-1.,1.))
        key=world%spec['privateGroups'],path
        if key not in labels:labels[key]=len(labels)
        return oracle.Node(owner=len(path)%2==0,info=labels[key],children={
            a:build(world,path+(a,)) for a in range(spec['branching'])})
    return [build(world,()) for world in range(spec['roots'])]


def timing(plan):
    cases=[]
    for index,spec in enumerate(plan['timing']['cases']):
        seed=plan['timingSeed']+index;roots=tree(spec,seed)
        a,ids,infos=oracle.instantiate(roots,seed);b,ids2,infos2=oracle.instantiate(roots,seed)
        assert ids==ids2 and infos==infos2
        seed_strategies((a,b),infos,seed)
        weights=[(0.,.25,.75,1.)[i%4] for i in range(len(ids))];side=bool(index%2)
        for _ in range(plan['timing']['warmupPasses']):
            getattr(a,OLD)(ids,side,weights);getattr(b,NEW)(ids,side,weights)
        identical(a,b,infos);trials=[]
        for trial in range(plan['timing']['trials']):
            order=[('old',a,OLD),('workspace',b,NEW)]
            if (trial+index)%2:order.reverse()
            elapsed={}
            for label,engine,method in order:
                call=getattr(engine,method);begin=time.perf_counter()
                for _ in range(plan['timing']['passesPerTrial']):call(ids,side,weights)
                elapsed[label]=time.perf_counter()-begin
            digest=identical(a,b,infos)
            trials.append(dict(index=trial,first=order[0][0],seconds=elapsed,
                               speedup=elapsed['old']/elapsed['workspace'],finalDigest=digest))
        cases.append(dict(**spec,seed=seed,infosets=len(infos),trials=trials,
                          medianSpeedup=statistics.median(t['speedup'] for t in trials)))
    logs=[math.log(t['speedup']) for case in cases for t in case['trials']]
    aggregate=math.exp(statistics.mean(logs));rng=random.Random(plan['bootstrapSeed']);samples=[]
    for _ in range(plan['timing']['bootstrapReplicates']):
        selected=[math.log(rng.choice(case['trials'])['speedup']) for case in cases for _ in case['trials']]
        samples.append(math.exp(statistics.mean(selected)))
    samples.sort();interval=[samples[int(.025*len(samples))],samples[int(.975*len(samples))]]
    useful=(aggregate>=plan['timing']['minimumGeometricSpeedup'] and interval[0]>1.
            and min(c['medianSpeedup'] for c in cases)>=plan['timing']['minimumCaseMedian'])
    return dict(passed=True,useful=useful,cases=cases,geometricSpeedup=aggregate,paired95Interval=interval,
                speedupIsNotStrength=True,engineGames=0)
