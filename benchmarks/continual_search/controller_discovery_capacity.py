"""Opt-in cold per-turn search with within-turn decision-directed root growth."""
import random
import time

from benchmarks.continual_search.controller_conditioned import Controller as Parent
from research.continual_search.discovery_capacity import Session, DiscoveryCapacityExceeded
from research.continual_search.bounded_discovery import select


class Controller(Parent):
    def __init__(self,side,seed,*,directed=False,stage=None):
        super().__init__(side,seed,continual=False,stage=stage)
        self.session=Session(side,seed+190001,continual=False,balanced_exploration=True)
        self.directed=directed;self.discovery_rng=random.Random(seed+390001)

    def play(self,observations,clock,increment,fixed_iterations=None):
        if fixed_iterations is not None: raise ValueError('Clocked discovery has no fixed-work override')
        import fow_bounded as runtime
        start=time.monotonic();allowance=runtime.budget(clock,increment)
        reserve=min(.15,.1*allowance);end=start+max(0.,allowance-reserve)
        self.accept(observations);legal=self.history.legal_moves()
        if not legal:return None,dict(terminal=True,ply=self.history.ply)
        self.session.state=None;move=min(legal,key=lambda m:m.uci());source='emergency';error=None
        self.enum.rescue_end=end-1.;first={};second={};discovery={};selected=[]
        sf=self.strategy._engine._stockfish;rules=self.strategy._engine.rules
        try:
            slices=self.enum.advance(min(end,start+min(1.,.3*allowance)))
            belief_seconds=time.monotonic()-start
            if self.enum.size:
                now=time.monotonic();first_end=min(end,now+.35*max(0.,end-now))
                with runtime.Turn(start+allowance-.01,first_end,len(self.enum.events),self.enum.digest):
                    runtime.check()
                    if sf._engine.p.poll() is not None:sf._restart_engine()
                    fens=self.enum.sample_root_fens(n=32,rng=self.root_rng)
                    move,first=self.session.solve(fens,self.history.current,None,legal,sf,rules)
                source='discovery-initial';initial_move=move
                initial_state=self.session.state
                # Sampling, scanning, fork, new-root initialization and refinement
                # all share the original turn deadline. Never reset the clock.
                with runtime.Turn(start+allowance-.01,end,len(self.enum.events),self.enum.digest):
                    runtime.check();now=time.monotonic()
                    probe_end=min(end,now+.20*max(0.,end-now))
                    pool=self.enum.sample_root_fens(n=min(4096,self.enum.size),rng=self.discovery_rng)
                    discovery=select(pool,fens,initial_move,self.side,seed=self.discovery_rng.getrandbits(63),end=probe_end)
                    selected=discovery['directed' if self.directed else 'random']
                    try:
                        move,second=self.session.reconsider(selected,self.history.current,legal,sf,rules,iterations=100000)
                        source='discovery-refined'
                    except (runtime.BudgetExpired, DiscoveryCapacityExceeded) as exc:
                        error=str(exc);self.session.state=initial_state;move=initial_move
                        discovery['refinementPreparationExpired']=isinstance(exc,runtime.BudgetExpired)
                        discovery['refinementCapacityExceeded']=isinstance(exc,DiscoveryCapacityExceeded)
            else: belief_seconds=time.monotonic()-start
        except runtime.BudgetExpired as exc:
            error=str(exc)
        finally:self.enum.rescue_end=None
        if move not in legal:raise ValueError('Discovery action outside private legal set')
        chosen=second or first
        if chosen and chosen['policy'].get(move.uci()) is None:raise ValueError('Published move lacks completed policy')
        self.own=move;self.last_commit=(self.history.ply,move.uci())
        row=dict(move=move.uci(),ply=self.history.ply,source=source,error=error,
            seconds=time.monotonic()-start,budgetSeconds=allowance,beliefSeconds=belief_seconds,
            currentWorlds=self.enum.size,beliefComplete=self.enum.native.finished(),snapshot=self.enum.snapshot.__dict__,
            search=chosen,initialSearch=first,refinedSearch=second,discovery=discovery,addedFens=selected,
            directed=self.directed,slices=slices,uci=dict(restarts=sf.restart_count,hardKills=sf._engine.p.stdout.hard_kills),
            privateHistoryOnly=True,usesOldCommitGuards=False,retainsAcrossTurns=False)
        return move,row
