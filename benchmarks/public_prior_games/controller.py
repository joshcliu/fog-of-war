"""Frozen v5 with private, full-support proposals; preprocessing is on clock."""
from collections import Counter
import time
from unittest.mock import patch

from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent
from benchmarks.public_policy.private_stream import Stream
from benchmarks.public_prior.inference import Exploration, Prior


class Counts:
    def __init__(self):
        self.calls = self.proposed = self.empty = 0
        self.actions = Counter()

    def append(self, event):
        self.calls += 1
        if event['proposed']:
            self.proposed += 1
            self.empty += event['leaf'] is None
            self.actions[str(event['action'])] += 1


class Controller(Parent):
    def __init__(self, side, seed, model, mode, mixture, stage=None):
        assert mode in ('learned', 'uniform') and mixture == .25
        self.private = Stream('white' if side else 'black')
        self.prior = Prior(model)
        self.mode, self.mixture = mode, mixture
        super().__init__(side, seed, stage, catastrophe_shortcircuit=True)

    def play(self, observations, clock, increment, fixed_iterations=None):
        import fow_bounded as runtime
        begin = time.monotonic()
        feature = None
        for view in observations:
            current = self.private.observe(view, clock)
            if current is not None:
                assert feature is None, 'Unrecorded intermediate own decision'
                feature = current
        assert feature is not None
        infer = time.monotonic()
        probabilities = self.prior(feature)
        inference = time.monotonic()-infer
        # Matched control pays the same encoding/inference cost and replaces
        # only the proposal distribution. It never uses model scores in search.
        if self.mode == 'uniform':
            probabilities = {move: 1/len(probabilities) for move in probabilities}
        counts = Counts()
        original_wrap, original_budget = runtime.wrap_eq, runtime.budget
        allowance = original_budget(clock, increment)
        prelude = time.monotonic()-begin
        assert prelude < allowance, 'Private proposal exhausted turn allowance'

        def wrap(engine):
            return Exploration(original_wrap(engine), probabilities, self.side, self.mixture, counts)

        def budget(c, inc):
            return max(0., original_budget(c, inc)-prelude)

        with patch.object(runtime, 'wrap_eq', wrap), patch.object(runtime, 'budget', budget):
            move, row = super().play(observations, clock, increment, fixed_iterations)
        assert move is not None and move.uci() in feature['legal']
        self.private.record(move.uci())
        row['parentBudgetSeconds'] = row['budgetSeconds']
        row['parentDecisionSeconds'] = row['decisionSeconds']
        row['budgetSeconds'] = allowance
        row['decisionSeconds'] = time.monotonic()-begin
        row['publicPrior'] = dict(mode=self.mode, mixture=self.mixture, features=feature,
            probabilities=probabilities, preludeSeconds=prelude, inferenceSeconds=inference,
            calls=counts.calls, proposed=counts.proposed, emptyProposals=counts.empty,
            rootActionCounts=dict(counts.actions), fullSupport=True,
            objectiveChanged=False, finalCommitChanged=False)
        return move, row
