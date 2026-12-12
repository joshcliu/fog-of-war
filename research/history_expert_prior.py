"""Explicit private opponent model for a new complete-history experiment.

The target prior changes from uniform to 50% uniform / 50% frozen predictor.
This is an assumed opponent policy, not a calibrated posterior or CFR reach.
The predictor itself already includes 10% uniform smoothing. No action loses
support. Past hidden actions are scored using that hypothetical player's view,
own actions and fixed clock input, never the actual hidden replay.
"""
from collections import OrderedDict
from dataclasses import replace
import math

from research.history_particles_native import NativeHistorySampler
from benchmarks.public_policy.learning_data import arrays
from benchmarks.public_policy.learning_model import Policy
from benchmarks.public_policy.private_stream import Stream


def feature_from_history(query,history):
    # The qualified expert encoder was trained on standard public starts only.
    import chess
    assert query.initial_fen==chess.STARTING_FEN
    side=not query.side;stream=Stream('white' if side else 'black');feature=None
    views=history.white_views if side else history.black_views
    for ply,view in enumerate(views):
        feature=stream.observe(view,180.)
        if feature is not None and ply<len(history.actions):stream.record(history.actions[ply])
    assert feature is not None
    return feature


class ExpertPrior:
    def __init__(self,checkpoint,mixture=.5,capacity=4096):
        import torch
        assert 0<=mixture<=1 and 1<=capacity<=4096
        payload=torch.load(checkpoint,map_location='cpu',weights_only=True)
        assert payload['arm']=='current'
        self.model=Policy('current');self.model.load_state_dict(payload['state']);self.model.eval()
        self.mixture=mixture;self.capacity=capacity;self.cache=OrderedDict()
        self.calls=0;self.hits=0;self.inferences=0

    def probabilities(self,query,history,legal):
        import torch
        self.calls+=1
        side=not query.side;views=history.white_views if side else history.black_views
        own=tuple((i,a) for i,a in enumerate(history.actions) if (i%2==0)==side)
        key=(side,views,own)
        if key in self.cache:
            self.hits+=1;self.cache.move_to_end(key);result=self.cache[key]
            assert tuple(result)==tuple(legal);return result
        feature=feature_from_history(query,history);assert feature['legal']==list(legal)
        with torch.inference_mode():
            values=self.model(*arrays([dict(features=feature)]))[0].double().tolist()
        self.inferences+=1;total=math.fsum(values)
        probabilities=[(1-self.mixture)/len(legal)+self.mixture*v/total for v in values]
        normalizer=math.fsum(probabilities)
        result=dict(zip(legal,[p/normalizer for p in probabilities]))
        assert all(math.isfinite(p) and p>0 for p in result.values())
        self.cache[key]=result
        if len(self.cache)>self.capacity:self.cache.popitem(last=False)
        return result

    def reset_cache(self):
        self.cache.clear();self.calls=self.hits=self.inferences=0


class ModeledHistorySampler(NativeHistorySampler):
    def __init__(self,*args,prior=None,target_mode='prior',**kwargs):
        super().__init__(*args,**kwargs)
        if self.proposal is not None:raise ValueError('This experiment fixes its proposal')
        if target_mode not in ('prior','uniform'):raise ValueError('Unknown target')
        self.prior=prior;self.target_mode=target_mode

    def _finish_particle(self):
        task=self.pending;probabilities=None
        if task['compatible'] and not task['own'] and self.prior is not None:
            legal=tuple(task['children'])
            assert len(legal)==task['legal_count']
            probabilities=self.prior.probabilities(self.query,task['parent'],legal)
            self.proposal=lambda _q,_h,moves:tuple(probabilities[m] for m in moves)
        super()._finish_particle()
        self.proposal=None
        if probabilities is not None and self.target_mode=='prior':
            child=self.next_particles[-1];action=child.actions[-1]
            # Inherited code used the uniform target, but the conditional
            # proposal above is already correct. Replace that one target term.
            correction=math.log(probabilities[action])+math.log(task['legal_count'])
            self.next_particles[-1]=replace(child,log_target=child.log_target+correction)
            self.next_logs[-1]+=correction

    def export(self):
        out=super().export()
        if self.prior is not None:
            if self.target_mode=='prior':
                out['target']='Smoothed frozen private Current predictor; recorded own actions interventions'
            out['expertGuidance']=dict(targetMode=self.target_mode,mixture=self.prior.mixture,
                fixedHypotheticalClock=180.,calls=self.prior.calls,
                hits=self.prior.hits,inferences=self.prior.inferences,cacheCapacity=self.prior.capacity)
        return out
