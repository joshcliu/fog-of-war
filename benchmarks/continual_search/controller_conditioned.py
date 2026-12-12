"""Private-observation controller for the isolated continual/cold comparison.

Reuses the qualified belief ledger and evaluator initialization, not Misty's
old search/commit guards. All per-turn work is charged to one existing budget.
"""
import time
from benchmarks.misty_idle_budget.policy import Controller as Infrastructure
from research.continual_search.session_conditioned import Session


class Controller(Infrastructure):
    def __init__(self,side,seed,*,continual=True,stage=None,research_startup_seconds=None,native_boundary=True,node_limit=32768):
        # Diagnostic-only initialization allowance, explicitly recorded. The
        # 13-second production startup remains default and separately audited.
        original_stage=stage or (lambda label:None)
        started=time.monotonic()
        def diagnostic_stage(label):
            original_stage(label)
            if label=='stockfish_spawned' and research_startup_seconds is not None:
                import fow_bounded as runtime
                runtime.INITIALIZATION_END=started+research_startup_seconds
        super().__init__(side,seed,diagnostic_stage)
        self.views=[];self.last_commit=None
        self.session=Session(side,seed+190001,continual=continual,native_boundary=native_boundary,nodes=node_limit)
        self.root_rng=__import__('random').Random(seed+290001)

    def accept(self,observations):
        for text in observations:
            super().accept([text]);self.views.append(text)

    def play(self,observations,clock,increment,fixed_iterations=None):
        import fow_bounded as runtime
        start=time.monotonic();allowance=runtime.budget(clock,increment)
        reserve=min(.15,.1*allowance);end=start+max(0.,allowance-reserve)
        self.accept(observations);legal=self.history.legal_moves()
        if not legal:return None,dict(terminal=True,ply=self.history.ply)
        move=min(legal,key=lambda m:m.uci());source='emergency';error=None
        transition=None
        if self.last_commit is not None:
            ply,own=self.last_commit
            if self.history.ply==ply+2:
                transition=(own,self.views[ply+1],self.views[ply+2])
        self.enum.rescue_end=end-1.
        slices=self.enum.advance(min(end,start+min(1.,.3*allowance)))
        belief_seconds=time.monotonic()-start;search={}
        sf=self.strategy._engine._stockfish
        try:
            with runtime.Turn(start+allowance-.01,end,len(self.enum.events),self.enum.digest):
                runtime.check()
                if self.enum.size:
                    if sf._engine.p.poll() is not None:sf._restart_engine()
                    fens=self.enum.sample_root_fens(n=32,rng=self.root_rng)
                    move,search=self.session.solve(fens,self.history.current,transition,legal,sf,
                        self.strategy._engine.rules,iterations=fixed_iterations if fixed_iterations is not None else 100000)
                    source='continual-search' if search['coldReason'] is None else 'cold-search'
                else:self.session.state=None
        except runtime.BudgetExpired as exc:
            error=str(exc);search=dict(self.session.report);self.session.state=None
        except BaseException:
            # Integrity errors fail qualification instead of silently counting
            # an arbitrary legal move as a clean completed search.
            self.session.state=None
            raise
        finally:self.enum.rescue_end=None
        if move not in legal:raise ValueError('Move outside current private legal set')
        self.own=move;self.last_commit=(self.history.ply,move.uci())
        row=dict(move=move.uci(),ply=self.history.ply,source=source,error=error,
            seconds=time.monotonic()-start,budgetSeconds=allowance,beliefSeconds=belief_seconds,
            currentWorlds=self.enum.size,beliefComplete=self.enum.native.finished(),
            snapshot=self.enum.snapshot.__dict__,search=search,slices=slices,
            uci=dict(restarts=sf.restart_count,hardKills=sf._engine.p.stdout.hard_kills),
            privateHistoryOnly=True,usesOldCommitGuards=False)
        return move,row
