"""Opt-in private-ledger lifecycle around the unchanged Idle Budget controller."""
import time

from benchmarks.misty_idle_budget.policy import Controller as ParentController
from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
from benchmarks.misty_repetition.knowledge import ExactHistory
from benchmarks.misty_repetition.search_hook import DrawContext


class CertifyingEnumerator(IdleBudgetEnumerator):
    def __init__(self, side, seed, publish):
        # No alternate starting boards or restored samples are accepted here.
        super().__init__(side, seed)
        self.publish = publish

    def advance(self, end):
        result = super().advance(end)
        # IdleBudget's internal continuation slices finish before publication.
        self.publish()
        return result


class Controller(ParentController):
    def __init__(self, side, seed, stage=None, *, certified_draws=False):
        self.certified_draws = certified_draws
        super().__init__(side, seed, stage)
        if not certified_draws:
            return
        self.draw_history = ExactHistory(side, complete_origin=True)
        self.draw_context = None
        self.draw_certificate_seconds = 0.
        self.enum = CertifyingEnumerator(side, seed, self._publish_draw_certificate)
        self.strategy._engine.enumerator = self.enum

    def _publish_draw_certificate(self):
        start = time.monotonic()
        self.enum.validate(self.enum.snapshot)
        stats = self.enum.native.stats()
        scheduling = self.enum.native.scheduling_stats()
        roots = self.enum.native.get_by_index([0]) if self.enum.size == 1 else []
        self.draw_history.observe(dict(ply=self.history.ply, endpoint=len(self.enum.events),
            digest=self.enum.digest, snapshot=self.enum.snapshot.__dict__,
            currentWorlds=self.enum.size, roots=roots, enumerationComplete=stats[3],
            truncated=stats[4], droppedContinuations=scheduling[2], error=None))
        self.draw_certificate_seconds += time.monotonic()-start

    def _draw_hook(self, eng, parent, children):
        import fow_bounded as runtime
        h = self.draw_history
        if h.current is None or h.committed is not None or max(h.counts.values(), default=0) < 2:
            return children
        turn = runtime.CURRENT
        if (turn is None or turn.phase != 'search' or turn.endpoint != h.ply
                or turn.endpoint != self.enum.snapshot.endpoint or turn.digest != self.enum.digest):
            raise ValueError('Draw history does not belong to the active private turn')
        self.enum.validate(self.enum.snapshot)
        if self.draw_context is None:
            self.draw_context = DrawContext(eng, parent, h, deadline=turn.search_deadline)
        return self.draw_context(eng, parent, children)

    def play(self, observations, clock, increment, fixed_iterations=None):
        if not self.certified_draws:
            return super().play(observations, clock, increment, fixed_iterations)
        from fow_chess.cfr import gt_cfr
        if gt_cfr._CERTIFIED_DRAW_HOOK is not None:
            raise ValueError('Another certified-draw search is active')
        self.draw_context = None
        self.draw_certificate_seconds = 0.
        gt_cfr._CERTIFIED_DRAW_HOOK = self._draw_hook
        try:
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is not None:
                # All original commit guards have already selected the actual
                # move. A proposed policy action is never inserted as history.
                assert self.own == move
                self.draw_history.commit(move.uci())
            ctx = self.draw_context
            row['certifiedRepetition'] = dict(enabled=True, endpoint=self.draw_history.ply,
                certificateSeconds=self.draw_certificate_seconds,
                exactCurrent=self.draw_history.current is not None,
                supportLost=self.draw_history.support_lost,
                witnesses=len(self.draw_history.witnesses),
                repeatedKeys=sum(n >= 2 for n in self.draw_history.counts.values()),
                checkedChildren=ctx.checked if ctx else 0,
                markedNodes=ctx.marked if ctx else [],
                cancelledBatches=ctx.cancelled if ctx else 0,
                committedMove=self.draw_history.committed)
            return move, row
        finally:
            gt_cfr._CERTIFIED_DRAW_HOOK = None
            self.draw_context = None
