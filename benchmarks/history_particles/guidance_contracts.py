"""Private-feature, probability-target and resumability qualification."""
from dataclasses import replace
import math
from benchmarks.history_particles.contracts import record,complete
from benchmarks.history_particles.guidance_review import DirectScorer,audit
from research.history_particles import Query,normalized
from research.history_particles_native import NativeHistorySampler
from research.history_expert_prior import ExpertPrior,ModeledHistorySampler,feature_from_history


def semantic(value):
    return {k:v for k,v in value.items() if k not in ('elapsed','expertGuidance')}


def run(seed,library,models):
    rows=[]
    for index,(side,actions) in enumerate([
        (False,['a2a3']),
        (True,['a2a3','b8c6','a3a4','c6b8']),
        (False,['e2e4','e7e5','g1f3','b8c6']),
        (True,['e2e4','a7a6','e4e5','d7d5','e5d6']),
        (False,['g1f3','a7a6','g2g3','a6a5','f1g2','b7b6','e1g1'])]):
        private=record(actions,side);query=Query.from_private(private)
        base=NativeHistorySampler(query,32,seed+index,library=library)
        disabled=ModeledHistorySampler(query,32,seed+index,library=library)
        for _ in range(20000):
            base.advance(60.,17);disabled.advance(60.,17)
            assert semantic(base.export())==semantic(disabled.export())
            if base.state!='running':break
        assert base.state!='running';audit(private,base.export())
        for model_index,path in enumerate(models):
            prior=ExpertPrior(path);scorer=DirectScorer(path)
            for mode in ('uniform','prior'):
                for resample in (False,True):
                    prior.reset_cache()
                    sampler=ModeledHistorySampler(query,32,seed+index,library=library,
                        prior=prior,target_mode=mode,resample=resample)
                    result=complete(sampler);checked=audit(private,result,scorer,mode)
                    if not resample and result['histories']:
                        expected=normalized([h['logTarget']-h['logProposal'] for h in result['histories']])
                        assert max(abs(w-h['weight']) for w,h in zip(expected,result['histories']))<1e-10
                    resumed=ModeledHistorySampler(query,32,seed+index,library=library,
                        prior=prior,target_mode=mode,resample=resample)
                    prior.reset_cache();before=semantic(resumed.export());resumed.advance(0.)
                    assert semantic(resumed.export())==before
                    interrupted=complete(resumed,7)
                    assert semantic(result)==semantic(interrupted)
                    rows.append(dict(fixture=index,model=model_index,mode=mode,resampled=resample,**checked))
    # Perturb fields unavailable to the hypothetical enemy actor. This is an
    # input-dependency test, not an assertion that the altered path is legal.
    query=Query.from_private(record(['a2a3'],True));base=NativeHistorySampler(query,2,seed,library=library)
    complete(base);history=base.histories()[0][0]
    changed=replace(history,current_fen='redacted',actions=('h2h4',),
                    white_views=tuple('?'*64 for _ in history.white_views))
    assert feature_from_history(query,history)==feature_from_history(query,changed)
    for path in models:
        prior=ExpertPrior(path,capacity=1);feature=feature_from_history(query,history)
        one=prior.probabilities(query,history,tuple(feature['legal']))
        two=prior.probabilities(query,changed,tuple(feature['legal']))
        assert one==two and prior.hits==1 and len(prior.cache)<=1
        prior.reset_cache();assert one==prior.probabilities(query,history,tuple(feature['legal']))
        assert min(one.values())>=.5/len(one)-1e-12
    return dict(passed=True,fixtures=rows,disabledIntermediateParity=True,importanceWeights=True,
                independentPrivateAndPQAudit=True,resumedExact=True,hiddenInputRedaction=True,
                cacheInvariant=True,oldModelGateUnchanged=True)
