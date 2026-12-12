"""Opt-in controller deltas over the frozen idle-budget parent.

The play path is derived explicitly from the deadline-contract controller so
emergency selection and backup work are charged inside the same turn deadline.
The disabled path delegates to the unchanged parent; no native code is patched.
"""
from collections import deque
import os
from pathlib import Path
import time

from benchmarks.misty_idle_budget.policy import Controller as ParentController
from benchmarks.misty_resilience import emergency, guard
from benchmarks.misty_resilience.shadow import ShadowBelief


class Controller(ParentController):
    def __init__(self, side, seed, stage=None, *, private_emergency=False,
                 evidence_guard=False, shadow_belief=False):
        super().__init__(side, seed, stage)
        self.private_emergency = private_emergency
        self.evidence_guard = evidence_guard
        self.shadow = ShadowBelief(side, seed) if shadow_belief else None
        self.recent = deque(maxlen=12)
        self.last_selected = 'main'
        if evidence_guard:
            import fow_bounded as runtime
            guard.install(runtime, self.strategy._engine)

    def play(self,observations,clock,increment,fixed_iterations=None):
        if not any((self.private_emergency, self.evidence_guard, self.shadow)):
            return super().play(observations, clock, increment, fixed_iterations)
        import chess
        import fow_bounded as runtime
        from fow_chess.selfplay import PerspectiveView
        from benchmarks.misty_bridge.adapter import decode
        start=time.monotonic();allowance=runtime.budget(clock,increment)
        reserve=min(.15,.10*allowance)
        final=start+max(0.,allowance-.01)
        search_end=start+max(0.,allowance-reserve)
        self.decision=None
        self.strategy._engine.enumerator = self.enum
        self.accept(observations)
        legal=self.history.legal_moves()
        if not legal:return None,dict(terminal=True,ply=self.history.ply)
        # An emergency is intentionally simple, current, and explicitly labelled.
        chosen=min(legal,key=lambda m:m.uci());source='emergency';error=None
        emergency_report = None
        if self.private_emergency:
            chosen, emergency_report = emergency.choose(self.history, legal, self.recent,
                end=min(final, time.monotonic()+min(.020, .02*allowance)))
        shadow_report = None
        if self.shadow:
            shadow_report = self.shadow.advance(self.enum,
                min(search_end, time.monotonic()+min(.100, .05*allowance)))
        self.enum.rescue_end = start+allowance-reserve-1.
        if self.shadow and self.shadow.ready(self.enum):
            # The small cursor can provide roots if the main ordinary update
            # fails. Retain the one-second search reserve without stalling for
            # main-only continuation first.
            self.enum.rescue_end = None
        try:
            slices=self.enum.advance(min(search_end,start+min(1.,.30*allowance)))
        finally:
            self.enum.rescue_end = None
        active = self.enum
        if not active.size and self.shadow and self.shadow.ready(self.enum):
            active = self.shadow.ledger
        selected = 'shadow' if active is not self.enum else 'main'
        if selected != self.last_selected:
            self.strategy._engine._prev_root_ids = None
        self.last_selected = selected
        self.strategy._engine.enumerator = active
        belief_seconds=time.monotonic()-start
        visible,pieces=decode(self.history.current)
        view=PerspectiveView(self.side,legal,visible,pieces,max(0,int(clock*1000)),int(increment*1000))
        with runtime.Turn(final,search_end,len(active.events),active.digest) as turn:
            turn.legal_moves=tuple(legal)
            turn.enumerator=active
            turn.perspective=self.side
            turn.visible_enemy_kings = {s for s,p in pieces.items()
                                        if p == chess.Piece(chess.KING, not self.side)}
            if self.evidence_guard:
                turn.evidence_guard = []
            turn.private_king=next((sq for sq,piece in pieces.items()
                if piece==chess.Piece(chess.KING,self.side)),None)
            try:
                runtime.check()
                if active.size:
                    sf=self.strategy._engine._stockfish
                    if sf._engine.p.poll() is not None:
                        # At most one repair next turn, charged to this clock.
                        sf._restart_engine()
                    self.strategy.set_time_budget(max(0.,search_end-time.monotonic()))
                    if fixed_iterations is not None:self.strategy._iterations=fixed_iterations
                    proposed=self.strategy.pick_move(view)
                    turn.phase='commit';runtime.check()
                    if pieces.get(proposed.from_square)==chess.Piece(chess.KING,self.side):
                        home=0 if self.side else 56
                        if proposed.from_square==home+4 and proposed.to_square in (home,home+7):
                            proposed=chess.Move(home+4,home+(2 if proposed.to_square==home else 6))
                    proposed=runtime.finish_king_guard(proposed)
                    if proposed not in legal:raise ValueError('searched move outside private legal set')
                    chosen=proposed;source='book' if self.strategy.last_policy_action and self.strategy.last_policy_action.endswith(':pre') else 'search'
                    # Atomic immutable publication only after the commit layer.
                    self.decision=(active.snapshot,chosen.uci())
            except runtime.BudgetExpired as exc:
                error=str(exc)
                retained=runtime.retained_move()
                if retained is not None:
                    chosen=retained;source='search_checkpoint'
                    self.decision=(active.snapshot,chosen.uci())
            if turn.interrupted:
                # A partially expanded tree cannot be carried into a later solve.
                self.strategy._engine._prev_root_ids=None
            sol=self.strategy._engine.last_solution if source in ('search','search_checkpoint') else None
            stats=active.native.stats();scheduling=active.native.scheduling_stats()
            row=dict(move=chosen.uci(),ply=self.history.ply,decisionSeconds=time.monotonic()-start,
                beliefSeconds=belief_seconds,inputClockSeconds=clock,budgetSeconds=allowance,
                endpoint=len(active.events),digest=active.digest,snapshot=active.snapshot.__dict__,
                inputWorlds=stats[0],currentWorlds=stats[1],cursorDepth=stats[2],enumerationComplete=stats[3],
                batchStats=active.native.batch_stats(),schedulerServices=scheduling[0],oldestServices=scheduling[1],droppedContinuations=scheduling[2],
                truncated=stats[4],transitions=stats[6],completedEndpoints=stats[7],source=source,error=error,
                searchInterrupted=turn.interrupted,completedPolicyRetained=turn.interrupted and sol is not None,
                iterations=sol.iterations if sol else 0,treeNodes=sol.total_tree_nodes if sol else 0,
                roots=self.strategy._engine.last_root_fens if sol else [],commits=turn.commits,
                guards=turn.guards,guardIncomplete=any(not g['completed'] for g in turn.guards),
                uci=dict(pid=self.strategy._engine._stockfish._engine.p.pid,
                    restarts=self.strategy._engine._stockfish.restart_count,
                    stops=self.strategy._engine._stockfish._engine.p.stdout.stops,
                    drains=self.strategy._engine._stockfish._engine.p.stdout.drains,
                    pending=self.strategy._engine._stockfish._engine.p.stdout.pending,
                    hardKills=self.strategy._engine._stockfish._engine.p.stdout.hard_kills),
                kingGuard=turn.king_guard,
                retainedCommitStage=turn.completed_move.stage if turn.completed_move else None,
                retainedCommitUsed=source=='search_checkpoint',
                policyAction=self.strategy.last_policy_action,slices=slices,
                virtualBytes=(int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE')
                              if Path('/proc/self/statm').exists() else None))
            row.update(privateEmergency=emergency_report, evidenceGuard=getattr(turn, 'evidence_guard', None),
                       shadowBelief=shadow_report, selectedBelief=selected,
                       mainBelief=dict(worlds=self.enum.size, complete=self.enum.native.finished(),
                           truncated=self.enum.native.stats()[4], snapshot=self.enum.snapshot.__dict__),
                       idleBeliefBudget=self.enum.idle_report)
            # Include accounting/selection in the same turn, not a free wrapper.
            row['decisionSeconds'] = time.monotonic()-start
        self.strategy._engine.enumerator = self.enum
        self.recent.append(chosen.uci())
        self.own=chosen
        return chosen,row

