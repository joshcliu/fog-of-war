"""Clock-aware Fogitos search on top of the Obscuro reconstruction.

Exact until a resource limit; then explicitly sample surviving hypotheses.
An exhausted/depleted search uses a legal observation-only heuristic.
"""
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
from policy import Agent
from reference.belief import BeliefLimit
from reference.bot import ReferenceAgent, main
from reference.search import Search, SearchDeadline
from research.recovery import Recovery


class AdaptiveAgent(ReferenceAgent):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not hasattr(self.belief, 'retain_sample'):
            raise ValueError('The research bot requires --backend native')
        self.increment = 2.
        self.retained_worlds = 4096
        self.worlds_ceiling = self.search.min_worlds
        self.fallback = Agent(self.side, seed=self.search.rng.getrandbits(64), mode='visible')
        self.observations = []
        self.pending_move = None
        self.approximate = False
        self.depleted = False
        self.reductions = 0
        self.fallbacks = 0
        self.sampling = random.Random(self.search.rng.getrandbits(64))
        self.construction_estimate = .003  # seconds per fresh world, updated online
        recovery_rng = random.Random()
        recovery_rng.setstate(self.sampling.getstate())
        self.recovery = Recovery(self.belief, recovery_rng)
        self.recovery.limit = 0  # opt-in experiment; does not change the incumbent

    def close(self):
        self.recovery.close()
        super().close()

    def reduce_belief(self, deadline, checkpoint_cursor=None):
        # Budget limits the approximation as well. Allow for generating many
        # successors per retained state and for the native deadline check.
        count = min(self.retained_worlds, max(1, self.belief.capacity // 64),
                    max(32, int(max(0., deadline-time.perf_counter()) * 16000)))
        # Copying a broad checkpoint is optional work; don't put it on an
        # emergency response path. This is a conservative estimate, not an OS
        # hard deadline (the same limitation applies to native move updates).
        if deadline-time.perf_counter() > .1 + len(self.belief.positions)*1e-7:
            self.recovery.save(checkpoint_cursor)
        self.belief.retain_sample(count, self.sampling)
        self.approximate = True
        self.reductions += 1

    def observe(self, view):
        self.observations.append(view)

    def choose(self, remaining=None):
        started = time.perf_counter()
        remaining = 180. if remaining is None else remaining
        reserve = min(.35, max(.015, remaining * .15))
        hard_end = started + max(0., remaining - reserve)
        # Spend ~one increment plus a fraction of the bank. Unlike half the
        # remaining clock, this leaves resources for a long game.
        turn_budget = min(max(0., remaining-reserve), self.increment + remaining / 35.)
        turn_end = min(hard_end, started + max(.01, turn_budget))
        events = []
        views, self.observations = self.observations, []
        for view in views:
            self.fallback.observe(view)
            self.history = self.recall.append(self.history, 'o:' + view)
        # Always have a cheap legal response before expensive enumeration/search.
        fallback_move = self.fallback.choose()
        if fallback_move is None:
            raise RuntimeError('No legal move in a nonterminal observation')
        if turn_end - time.perf_counter() < .02:
            # Keep protocol and observed history correct even when there is no
            # time left to maintain a complete position set.
            self.depleted = True
            events.append('clock-emergency')
        if not self.depleted and len(self.belief.positions) > 8192 and turn_budget < .5:
            self.reduce_belief(hard_end)
            events.append('pre-move-clock-reduction')
        if self.pending_move is not None:
            self.recovery.record('move', self.pending_move.uci())
            if not self.depleted:
                self.belief.record_move(self.pending_move)
        self.pending_move = None
        belief_start = time.perf_counter()
        belief_end = min(turn_end, belief_start + max(.001, turn_budget * .35))
        for view in views:
            self.recovery.record('observe', view)
            if self.depleted:
                continue
            try:
                budget = belief_end - time.perf_counter()
                if budget <= .002:
                    raise TimeoutError('No enumeration time left')
                self.belief.observe(view, seconds=budget)
            except (BeliefLimit, TimeoutError) as error:
                # Native updates are transactional: sample the last complete set,
                # then apply the SAME missed observation, never skip evidence.
                self.reduce_belief(hard_end, len(self.recovery.operations)-1)
                events.append(type(error).__name__)
                try:
                    self.belief.observe(view, seconds=max(.001, min(.05, hard_end-time.perf_counter())))
                except (RuntimeError, TimeoutError) as retry:
                    self.depleted = True
                    events.append('depleted:' + str(retry))
            except RuntimeError as error:
                if str(error) != 'Native belief: empty':
                    raise
                self.depleted = True
                events.append('depleted:empty')
        recovery_started = time.perf_counter()
        recovery_attempts = 0
        if self.depleted and self.recovery.limit and turn_end-recovery_started > .1:
            recovery_end = min(turn_end-.05, recovery_started + min(1., .2*turn_budget))
            if self.recovery.recover(recovery_end, self.retained_worlds):
                self.depleted = False
                self.approximate = True
                self.search = Search(self.side, self.recall, self.evaluators,
                                     self.search.rng, self.worlds_ceiling, self.belief)
                events.append('belief-recovered')
            recovery_attempts = self.recovery.last_attempts
        recovery_seconds = time.perf_counter()-recovery_started
        belief_seconds = time.perf_counter() - belief_start
        move, metrics = fallback_move, {}
        available = turn_end - time.perf_counter()
        if not self.depleted and available >= .05:
            # Adapt only the extension's root budget. Reference stays at 256.
            self.search.min_worlds = min(self.worlds_ceiling,
                                        max(1, int(.4 * available / self.construction_estimate)))
            loop_seconds = min(self.seconds, available * .5)
            search_end = min(hard_end, turn_end) - min(.03, available * .1)
            for evaluator in self.evaluators:
                evaluator.engine.timeout = min(.3, max(.01, search_end-time.perf_counter()))
            try:
                move, metrics = self.search.solve(self.belief, self.history, loop_seconds,
                                                  self.rounds, self.parallel, search_end)
                fresh = metrics['freshWorlds']
                if fresh:
                    measured = metrics['constructionSeconds'] / fresh
                    self.construction_estimate = max(.0001, .5*self.construction_estimate + .5*measured)
            except (SearchDeadline, TimeoutError) as error:
                events.append('search-deadline:' + type(error).__name__)
                # A half-built gadget is not a valid blueprint for the next turn.
                self.search = Search(self.side, self.recall, self.evaluators,
                                     self.search.rng, self.worlds_ceiling, self.belief)
        if not metrics:
            self.fallbacks += 1
        self.last_metrics = {
            'positions': 0 if self.depleted else len(self.belief.positions),
            'rootWorlds': 0, 'infosets': 0, 'mixedActions': 1,
            'constructionSeconds': 0., 'searchSeconds': 0.,
            **metrics,
            'beliefSeconds': belief_seconds, 'beliefPeak': self.belief.peak,
            'approximateBelief': self.approximate, 'depleted': self.depleted,
            'reductions': self.reductions, 'fallbacks': self.fallbacks,
            'retainedWorldsLimit': self.retained_worlds,
            'fallback': not bool(metrics), 'resourceEvents': events,
            'decisionSeconds': time.perf_counter()-started,
            'clockAtPrompt': remaining, 'turnBudget': turn_budget,
            'recoveryAttempts': recovery_attempts,
            'recoverySuccesses': self.recovery.successes,
            'recoverySeconds': recovery_seconds if recovery_attempts else 0.,
            'checkpointPositions': sum(len(b.positions) for _, b in self.recovery.checkpoints),
            'stockfishCalls': sum(e.calls for e in self.evaluators),
            'castlingEvalFallbacks': sum(e.castle_fallbacks for e in self.evaluators),
        }
        return move

    def record_move(self, move):
        # O(1) on the response path; deferred belief update is charged next turn.
        self.pending_move = move
        self.fallback.record_move(move)
        self.history = self.recall.append(self.history, 'a:' + move.uci())


if __name__ == '__main__':
    main(AdaptiveAgent)
