"""Encoder equality and fixed-work trajectory parity before timing comparisons."""
from dataclasses import replace
import time

import chess
import torch
from benchmarks.history_particles.contracts import record
from benchmarks.history_particles.guidance_review import DirectScorer
from benchmarks.particle_gibbs.qualify import finish
from benchmarks.particle_gibbs_prior.reference import Auditor
from benchmarks.public_policy.learning_data import arrays
from research.history_particles import Query,initial_history
from research.history_expert_prior import ExpertPrior,feature_from_history
from research.current_prior_compact import CompactPrior,signature,feature
from research.particle_gibbs import ChessModel,Sweep
from research.particle_gibbs_prior import ModeledChess
from benchmarks.submission_composition.study import read,save


def features(query,node,legal):
    old=arrays([dict(features=feature_from_history(query,node))])
    new=arrays([dict(features=feature(signature(query,node,legal)))])
    assert torch.equal(old[0][:,:20],new[0][:,:20])
    assert all(torch.equal(a,b) for a,b in zip(old[1:],new[1:]))


def path_checks(private,actions,library,old,fast):
    q=Query.from_private(private);m=ChessModel(q,library);node=initial_history(q);count=0
    for depth,action in enumerate(actions):
        _,_,turn,children=m._facts(node.current_fen)
        legal=tuple(sorted(c[0] for c in children))
        if turn!=q.side:
            features(q,node,legal)
            a=old.probabilities(q,node,legal);b=fast.probabilities(q,node,legal);assert a==b
            # Change only unavailable full-board fields and the other actor's views.
            fields=dict(current_fen='unavailable')
            fields['white_views' if q.side else 'black_views']=tuple('?'*64 for _ in node.white_views)
            hidden=replace(node,**fields)
            assert fast.probabilities(q,hidden,legal)==b
            count+=1
        node=next(child for child,_ in m.options(node) if child.actions[-1]==action)
    return count


def run(plan,root):
    fixtures=[(False,['a2a3']),
        (True,['a2a3','b8c6','a3a4','c6b8']),
        (True,['e2e4','a7a6','e4e5','d7d5','e5d6']),
        (False,['g1f3','a7a6','g2g3','a6a5','f1g2','b7b6','e1g1'])]
    rows=[];collisions=[]
    for mi,path in enumerate(plan['models']):
        old=ExpertPrior(root/path);fast=CompactPrior(root/path,capacity=1)
        for i,(side,actions) in enumerate(fixtures):
            private=record(actions,side);query=Query.from_private(private)
            checks=path_checks(private,actions,root/plan['library'],old,fast)
            old.reset_cache();fast.reset_cache()
            a=Sweep(ModeledChess(query,root/plan['library'],prior=old),actions,8,'pgas',plan['contractSeed']+i)
            b=Sweep(ModeledChess(query,root/plan['library'],prior=fast),actions,8,'pgas',plan['contractSeed']+i)
            b.advance(0.);assert b.result is None and b.operations==0
            first=finish(a,100000);second=finish(b,1);assert first==second
            Auditor(private,DirectScorer(root/path)).check(second['actions'],second)
            rows.append(dict(model=mi,fixture=i,checkedPrefixes=checks,cacheCapacity=1,
                output=second,interruptedParity=True,hiddenInputRedaction=True))
        # Distinct legal histories can expose identical Current-policy inputs.
        # Sharing their evaluation must not merge their stored paths/targets.
        sequences=[['g1f3','a7a6','b1c3','a6a5','f3g1','b7b6','c3b1','b6b5','e2e4','b5b4'],
                   ['b1c3','a7a6','g1f3','a6a5','c3b1','b7b6','f3g1','b6b5','e2e4','b5b4']]
        nodes=[]
        for actions in sequences:
            q=Query.from_private(record(actions,False));model=ChessModel(q,root/plan['library'])
            node=initial_history(q)
            for a in actions:node=next(c for c,_ in model.options(node) if c.actions[-1]==a)
            legal=tuple(sorted(c[0] for c in model._facts(node.current_fen)[3]))
            nodes.append((q,node,legal));features(q,node,legal)
        assert nodes[0][1].actions!=nodes[1][1].actions
        assert signature(*nodes[0])==signature(*nodes[1])
        old.reset_cache();fast.reset_cache()
        for q,node,legal in nodes:assert old.probabilities(q,node,legal)==fast.probabilities(q,node,legal)
        assert fast.inferences==1 and fast.hits==1 and fast.prefix_hits==0
        collisions.append(dict(model=mi,distinctHistories=2,sharedInferences=1))
    return dict(passed=True,fixtures=rows,encodedInputsExactlyEqual=True,
        probabilitiesExactlyEqual=True,noBeliefHistoriesMerged=True,collisions=collisions)


def per_case(plan,root,case):
    spec=plan['cases'][case];private=read(root/spec['query']);q=Query.from_private(private)
    rows=[]
    for mi,path in enumerate(plan['models']):
        old=ExpertPrior(root/path);fast=CompactPrior(root/path)
        checked=path_checks(private,spec['referenceActions'],root/plan['library'],old,fast)
        outputs={};timing={};stats={}
        order=['old','fast'] if (case+mi)%2==0 else ['fast','old']
        for arm in order:
            prior=old if arm=='old' else fast;prior.reset_cache()
            model=ModeledChess(q,root/plan['library'],prior=prior)
            reference=spec['referenceActions'];items=[];began=time.monotonic()
            for k in range(plan['paritySweeps']):
                engine=Sweep(model,reference,plan['particles'],'pgas',plan['paritySeed']+case*1000+mi*100+k)
                item=finish(engine,100000);items.append(item);reference=item['actions']
            timing[arm]=time.monotonic()-began
            outputs[arm]=items;stats[arm]=dict(calls=prior.calls,hits=prior.hits,inferences=prior.inferences)
        assert outputs['old']==outputs['fast']
        auditor=Auditor(private,DirectScorer(root/path))
        for item in outputs['fast']:auditor.check(item['actions'],item)
        rows.append(dict(model=mi,checkedPrefixes=checked,seconds=timing,
            speedup=timing['old']/timing['fast'],stats=stats,outputs=outputs['fast']))
    save(root/plan['output']/f'parity-case-{case:02}.json',dict(passed=True,case=case,rows=rows))
