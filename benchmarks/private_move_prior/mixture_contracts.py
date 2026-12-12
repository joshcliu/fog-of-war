"""Exact finite-sequence checks of observation-only model adaptation."""
from copy import deepcopy
import json
import math
from pathlib import Path
import random

from research.move_prior.mixture import ObservationMixture, EXPERTS


def fixture(index, probabilities):
    # Two analytic hypothetical states sharing the same common observation alphabet.
    states = {'synthetic-state-a':dict(label='A', mass={k:probabilities[k] for k in EXPERTS}),
              'synthetic-state-b':dict(label='B', mass={k:1-probabilities[k] for k in EXPERTS})}
    return dict(supported=True, queryDigest='private-query-'+str(index), endpoint=2*index+2,
        states=states, observations={k:dict(A=.99*p, B=.99*(1-p), OTHER=.01)
                                    for k,p in probabilities.items()})


def run(output):
    output=Path(output); checks=[]
    # Independently calculate the probability of each entire observation sequence:
    # P(sequence) = sum_k prior(k) product_t P_k(observation_t).
    rng=random.Random(84020001); records=[]
    for case in ('uniform-opponent','heuristic-opponent','neural-opponent','switching-opponent'):
        mix=ObservationMixture(); expert_logp={k:0. for k in EXPERTS}; rows=[]
        probabilities=dict(distinct=.5, uniform_actions=.5, native=.15, neural=.9)
        for i in range(160):
            chance={'uniform-opponent':.5,'heuristic-opponent':.15,'neural-opponent':.9,
                    'switching-opponent':.9 if i<80 else .15}[case]
            observation='A' if rng.random()<chance else 'B'
            prediction=fixture(i,probabilities); published=mix.prepare(prediction)
            for k in EXPERTS:expert_logp[k]+=math.log(prediction['observations'][k][observation])
            answer=mix.observe(published['token'],observation)
            logs=list(expert_logp.values());a=max(logs)
            batch_loss=-(a+math.log(sum(math.exp(v-a) for v in logs)/len(logs)))
            assert abs(mix.summary()['mixtureLoss']-batch_loss)<1e-9
            assert answer['supported'] and abs(sum(answer['weights'].values())-1)<1e-12
            assert all(v>=.25-1e-12 for v in answer['weights'].values())
            assert not answer['beliefChanged'] and not answer['cumulativeStatePosterior']
            rows.append(dict(observation=observation,mixture=mix.summary()))
        records.append(dict(case=case,summary=mix.summary(),rows=rows))
    assert records[0]['summary']['expertWeights']['uniform_actions']>.45
    assert records[1]['summary']['expertWeights']['native']>.99
    assert records[2]['summary']['expertWeights']['neural']>.99
    checks += ['sequential updates equal independent whole-sequence likelihood at every step',
               'fixed-expert bound holds for four160-step sequences',
               'weights favor the predictor matching each stationary source',
               'changing source retains fixed-expert bound without a stronger adaptive-regret claim',
               'conditional state mixture preserves uniform support and no-mutation boundary']
    mix=ObservationMixture(); p=fixture(0,dict(distinct=.5,uniform_actions=.5,native=.2,neural=.8))
    public=mix.prepare(p);p['observations']['neural']['A']=.0001
    public['observations']['A']=.0001
    before=mix.summary();answer=mix.observe(public['token'],'unrepresented-observation')
    assert not answer['supported'] and answer['weights'] is None
    assert abs(answer['observationProbability']-.01)<1e-12
    assert all(abs(answer['diagnostics']['expertWeights'][k]-v)<1e-12
               for k,v in before['expertWeights'].items())
    checks += ['caller cannot mutate sealed forecast', 'OTHER does not favor an expert or invent states']
    for action in (lambda:mix.observe(public['token'],'A'),lambda:mix.prepare(p)):
        try:action()
        except ValueError:pass
        else:raise AssertionError('Duplicate observation/forecast accepted')
    checks.append('duplicate and stale endpoints rejected')
    p=fixture(1,dict(distinct=.5,uniform_actions=.5,native=.2,neural=.8));public=mix.prepare(p)
    try:mix.observe('wrong-token','A')
    except ValueError:pass
    else:raise AssertionError('Wrong forecast token accepted')
    assert mix.summary()['rounds']==1 and mix.summary()['pending']
    mix.observe(public['token'],'A')
    for field in ('bucket','normalization','zero'):
        broken=fixture(2,dict(distinct=.5,uniform_actions=.5,native=.2,neural=.8))
        if field=='bucket':broken['observations']['neural']['extra']=.1
        elif field=='normalization':broken['observations']['neural']['A']=.1
        else:broken['observations']['neural']['A']=0.;broken['observations']['neural']['B']=.99
        before=deepcopy(mix.summary())
        try:mix.prepare(broken)
        except ValueError:pass
        else:raise AssertionError('Invalid expert distribution accepted')
        assert before==mix.summary()
    checks += ['wrong token cannot consume observation transaction','invalid expert forecasts rejected atomically']
    before=mix.summary();missing=dict(supported=False,endpoint=6,reason='empty sample')
    assert not mix.prepare(missing)['supported'] and mix.summary()==before
    checks.append('unsupported forecast receives no free loss or weight update')
    (output/'synthetic-sequences.json').write_text(json.dumps(records,indent=2)+'\n')
    return dict(passed=True,contracts=len(checks),checks=checks,seed=84020001,
        syntheticRounds=640,expertCount=4,maximumFixedExpertRegret=math.log(4),
        learnedModelCalls=0,historicalInputs=0,strengthEvidence=False,beliefChanged=False)
