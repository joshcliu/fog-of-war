"""Equivalent Current-policy evaluation from sufficient private inputs.

Only policy computation is shared. Histories, repetitions and accumulated path
probabilities remain distinct in the sampler. This adapter is for the frozen
'current' architecture only, not a memory model or an arbitrary hidden FEN.
"""
import math
from collections import OrderedDict

from research.history_expert_prior import ExpertPrior
from benchmarks.public_policy.learning_data import arrays
from uniform_random import ObservationTracker, candidates


def signature(query, history, legal):
    import chess
    assert query.initial_fen==chess.STARTING_FEN
    side=not query.side
    views=history.white_views if side else history.black_views
    assert len(views)==len(history.actions)+1 and (len(history.actions)%2==0)==side
    tracker=ObservationTracker(side);last=None
    for ply,view in enumerate(views):
        tracker.observe(view)
        if (ply%2==0)==side and ply<len(history.actions):
            last=history.actions[ply]
            tracker.record_move(chess.Move.from_uci(last))
    return (side,tracker.current,tracker.previous,tracker.rights,last,len(history.actions),tuple(legal))


def feature(key):
    side,current,previous,rights,last,ply,legal=key
    board,moves=candidates(current,side,rights,previous)
    assert sorted(m.uci() for m in moves)==list(legal)
    return dict(side='white' if side else 'black',view=current,previousView=previous,
        memory='?'*64,ages=[0]*64,rights=rights,ep=board.ep_square,lastOwnMove=last,
        clock=180.,ply=ply,legal=list(legal))


class CompactPrior(ExpertPrior):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.prefix_cache=OrderedDict()
        self.prefix_hits=0

    def reset_cache(self):
        super().reset_cache()
        self.prefix_cache.clear();self.prefix_hits=0

    def probabilities(self,query,history,legal):
        import torch
        self.calls+=1
        side=not query.side
        views=history.white_views if side else history.black_views
        own=tuple((i,a) for i,a in enumerate(history.actions) if (i%2==0)==side)
        prefix=(side,views,own,tuple(legal))
        if prefix in self.prefix_cache:
            self.hits+=1;self.prefix_hits+=1;self.prefix_cache.move_to_end(prefix)
            return self.prefix_cache[prefix]
        key=signature(query,history,legal)
        if key in self.cache:
            self.hits+=1;self.cache.move_to_end(key)
            result=self.cache[key]
        else:
            encoded=feature(key)
            with torch.inference_mode():
                values=self.model(*arrays([dict(features=encoded)]))[0].double().tolist()
            self.inferences+=1;total=math.fsum(values)
            probabilities=[(1-self.mixture)/len(legal)+self.mixture*v/total for v in values]
            normalizer=math.fsum(probabilities)
            result=dict(zip(legal,[p/normalizer for p in probabilities]))
            assert all(math.isfinite(p) and p>0 for p in result.values())
            self.cache[key]=result
            if len(self.cache)>self.capacity:self.cache.popitem(last=False)
        # This second bounded cache avoids re-walking a previously scored exact
        # private prefix. It stores only the same policy, not a merged history.
        self.prefix_cache[prefix]=result
        if len(self.prefix_cache)>self.capacity:self.prefix_cache.popitem(last=False)
        return result
