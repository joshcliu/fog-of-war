"""Opt-in continuation within unused turn time; frozen native state is unchanged."""
import time

from benchmarks.misty_deadline_contract.adapter import Controller as ParentController
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator as ParentEnumerator

SEARCH_RESERVE_SECONDS = 1.0


class IdleBudgetEnumerator(ParentEnumerator):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.rescue_end = None
        self.idle_report = None

    def advance(self, end):
        slices = super().advance(end)
        before = self.native.stats()
        extra_start = time.monotonic()
        extra_slices = 0
        while (self.rescue_end is not None and not self.size
               and not self.native.finished() and time.monotonic() < self.rescue_end):
            # Each parent call publishes a complete current-endpoint snapshot.
            # Stop as soon as a usable output appears; never relabel old input.
            slices.extend(super().advance(min(self.rescue_end, time.monotonic()+.005)))
            extra_slices += 1
        self.idle_report = dict(
            initialWorlds=before[1], initialComplete=before[3],
            extraSlices=extra_slices,
            extraSeconds=time.monotonic()-extra_start if extra_slices else 0.,
            recovered=before[1] == 0 and self.size > 0,
            finalWorlds=self.size, finalComplete=self.native.finished(),
            searchReserveSeconds=SEARCH_RESERVE_SECONDS)
        return slices


class Controller(ParentController):
    def __init__(self, side, seed, stage=None):
        super().__init__(side, seed, stage)
        # Construction has consumed no private observations. Replace only the
        # ordinary initial ledger, retaining the exact native class/cap/seed.
        self.enum = IdleBudgetEnumerator(side, seed)
        self.strategy._engine.enumerator = self.enum

    def play(self, observations, clock, increment, fixed_iterations=None):
        import fow_bounded as runtime
        # This deadline starts just before the parent's timer, so it is slightly
        # conservative. The parent still owns search, commit and final deadlines.
        start = time.monotonic()
        allowance = runtime.budget(clock, increment)
        reserve = min(.15, .10*allowance)
        self.enum.rescue_end = start+allowance-reserve-SEARCH_RESERVE_SECONDS
        self.enum.idle_report = None
        try:
            move, row = super().play(observations, clock, increment, fixed_iterations)
            row['idleBeliefBudget'] = self.enum.idle_report
            return move, row
        finally:
            self.enum.rescue_end = None

