"""Fixed-lag smoothing for replay-valid histories; experimental and default off.

The potential is a positive-floor likelihood of the next hidden action and its
adjacent recorded own actions. These are already-observed transcript entries,
not future game information. A telescoping potential ratio changes intermediate
resampling targets, while the endpoint potential is exactly one. The final
target remains uniform legal hidden actions conditioned on the private record.

This is a finite-window, exact-rules twist, not a trained SIXO reproduction.
Each lookahead task expands at most one hidden move and two own interventions.
"""
from collections import Counter, OrderedDict
import math

from research.history_particles_native import NativeHistorySampler, NativeRules


class BridgePotential:
    def __init__(self, query, library, floor=.01, capacity=4096):
        if not 0 < floor <= 1 or not 1 <= capacity <= 65536:
            raise ValueError('Invalid positive potential floor/cache size')
        self.query=query; self.rules=NativeRules(library)
        self.floor=floor; self.capacity=capacity; self.cache=OrderedDict()
        self.own=dict(query.own_moves); self.end=len(query.observations)-1
        self.calls=0; self.hits=0; self.batches=0

    def _expand(self, fen, follow=''):
        self.batches+=1
        return self.rules.expand(fen, follow)

    def _valid(self, facts, keys, depth):
        if facts.view(self.query.side)!=self.query.observations[depth]: return False
        needs_live=depth < self.end or self.query.live_endpoint
        return not needs_live or not NativeHistorySampler._terminal(facts, keys)

    def value(self, fen, keys, depth):
        self.calls+=1
        if depth==self.end: return 1.
        # Repetition counts are part of the rules state; board-only caching
        # would conflate paths that can and cannot continue. No policy cached.
        key=(fen, frozenset(Counter(keys).items()), depth)
        if key in self.cache:
            self.hits+=1; self.cache.move_to_end(key); return self.cache[key]
        p=self._likelihood(fen, keys, depth)
        assert math.isfinite(p) and 0 <= p <= 1
        value=self.floor+(1-self.floor)*p
        self.cache[key]=value
        if len(self.cache)>self.capacity: self.cache.popitem(last=False)
        return value

    def _likelihood(self, fen, keys, depth):
        own_turn=(fen.split()[1]=='w')==self.query.side
        if own_turn:
            facts, children=self._expand(fen)
            if NativeHistorySampler._terminal(facts, keys): return 0.
            edge=children.get(self.own[depth+1])
            if edge is None: return 0.
            depth+=1; keys=keys+(edge.child.key,)
            if not self._valid(edge.child, keys, depth): return 0.
            if depth==self.end: return 1.
            fen=edge.child.fen.decode()
        # Exactly one hidden action, plus a known own action if present.
        follow=self.own[depth+2] if depth+2 <= self.end else ''
        facts, children=self._expand(fen, follow)
        if NativeHistorySampler._terminal(facts, keys) or not children: return 0.
        compatible=0
        for edge in children.values():
            child_keys=keys+(edge.child.key,)
            if not self._valid(edge.child, child_keys, depth+1): continue
            if follow:
                if not edge.has_follow: continue
                follow_keys=child_keys+(edge.follow.key,)
                if not self._valid(edge.follow, follow_keys, depth+2): continue
            compatible+=1
        return compatible/len(children)


class BridgeHistorySampler(NativeHistorySampler):
    def __init__(self, *args, library, mode='off', floor=.01, **kwargs):
        super().__init__(*args, library=library, **kwargs)
        if self.proposal is not None or mode not in ('off','proposal','twisted'):
            raise ValueError('Bridge requires its own proposal and a known mode')
        self.mode=mode
        self.bridge=None if mode=='off' else BridgePotential(self.query, library, floor)
        self.bridge_rows=[]; self.bridge_generations=[]

    def _finish_particle(self):
        if self.bridge is None: return super()._finish_particle()
        task=self.pending
        if not task['compatible']: return super()._finish_particle()
        # Keep progress between advance() slices. Never score an unbounded list
        # in one callback: one potential, <=2 native batches, per operation.
        if 'parentPotential' not in task:
            p=task['parent']
            task['parentPotential']=self.bridge.value(p.current_fen,p.repetition_keys,self.depth)
            task['childPotentials']=[]
            return
        values=task['childPotentials']; choices=task['compatible']
        if len(values)<len(choices):
            _,fen,keys=choices[len(values)]
            values.append(self.bridge.value(fen,keys,self.depth+1))
            return
        if not task['own']:
            probabilities={c[0]:v for c,v in zip(choices,values)}
            self.proposal=lambda _query,_history,moves:tuple(probabilities[m] for m in moves)
        before=len(self.next_particles)
        parent_weight=self.weights[self.parent_index]
        super()._finish_particle(); self.proposal=None
        assert len(self.next_particles)==before+1
        child=self.next_particles[-1]
        index=next(i for i,c in enumerate(choices) if c[0]==child.actions[-1])
        log_ratio=math.log(values[index])-math.log(task['parentPotential'])
        if self.mode=='twisted': self.next_logs[-1]+=log_ratio
        self.bridge_rows.append(dict(parentWeight=parent_weight,
            logP=child.log_target-task['parent'].log_target,
            logQ=child.log_proposal-task['parent'].log_proposal,
            parentPotential=task['parentPotential'],childPotential=values[index],
            unnormalizedLogWeight=self.next_logs[-1],
            pathId=child.identity))

    def _finish_generation(self):
        if self.bridge is not None:
            self.bridge_generations.append(dict(ply=self.depth+1,rows=self.bridge_rows))
            self.bridge_rows=[]
        super()._finish_generation()

    def export(self):
        out=super().export()
        if self.bridge is not None:
            out['bridge']=dict(mode=self.mode,positiveFloor=self.bridge.floor,
                cacheCapacity=self.bridge.capacity,calls=self.bridge.calls,
                hits=self.bridge.hits,nativeBatches=self.bridge.batches,
                maximumObservedPly=self.bridge.end,endpointPotential=1.,
                targetUnchanged=True,generations=self.bridge_generations)
        return out
