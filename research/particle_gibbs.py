"""Resumable conditional SMC on complete action histories, default-off research.

PG fixes the reference ancestor. MH-PGAS proposes an ancestor from the previous
particle weights, then accepts using the FULL remaining reference-action
likelihood. That cancels the proposal's ancestor weight in the MH ratio.
No truncated suffix, fabricated board, or uncorrected 'plausibility' filter.

Only the selected terminal trajectory is a Markov-kernel output. The internal
conditional population is not exported as independent posterior samples.
Finite runs initialized from an approximate history do not certify convergence.
"""
from collections import OrderedDict, Counter
import math
import random
import time

from research.history_particles import History, initial_history
from research.history_particles_native import NativeRules


class Choices:
    def __init__(self, seed):
        self.rng = random.Random(seed)

    def pick(self, weights):
        total = math.fsum(weights)
        if total <= 0 or not math.isfinite(total):
            raise ValueError('Invalid categorical weights')
        positive = [i for i, w in enumerate(weights) if w > 0]
        if len(positive) == 1:
            return positive[0]
        point = self.rng.random() * total
        cumulative = 0.
        for i in positive:
            cumulative += weights[i]
            if point < cumulative:
                return i
        return positive[-1]


class Sweep:
    """One PG or exact-suffix MH-PGAS transition, paused at bounded operations."""
    def __init__(self, model, reference, particles=16, mode='pgas', seed=0, chooser=None):
        if mode not in ('pg', 'pgas') or particles < 2:
            raise ValueError('Expected PG/PGAS and at least two particles')
        if len(reference) != model.end:
            raise ValueError('Reference length mismatch')
        self.model, self.reference = model, tuple(reference)
        self.n, self.mode = particles, mode
        self.chooser = chooser if chooser is not None else Choices(seed)
        self.result = None
        self.operations = self.suffix_steps = self.proposals = self.accepted = 0
        self.changed_ancestry = self.stages = 0
        self.maximum_atomic_seconds = 0.
        self._iterator = self._run()

    def _options(self, node):
        options = self.model.options(node)
        if any(not math.isfinite(p) or p <= 0 for _, p in options):
            raise ValueError('Nonpositive target transition')
        yield
        return options

    def _suffix(self, node):
        """gamma_T(prefix + reference suffix) / gamma_depth(prefix), in log space."""
        value = 0.
        while len(node.actions) < self.model.end:
            depth = len(node.actions)
            options = yield from self._options(node)
            self.suffix_steps += 1
            found = next(((child, p) for child, p in options
                          if child.actions[-1] == self.reference[depth]), None)
            if found is None:
                return -math.inf
            node, p = found
            value += math.log(p)
        return value

    def _ancestor(self, population, weights):
        current = self.n - 1
        if self.mode == 'pg':
            return current
        proposed = self.chooser.pick(weights)
        self.proposals += 1
        if population[proposed].actions == population[current].actions:
            return proposed
        old = yield from self._suffix(population[current])
        if not math.isfinite(old):
            raise RuntimeError('Reference ancestor lost full-suffix support')
        new = yield from self._suffix(population[proposed])
        probability = math.exp(min(0., new - old)) if math.isfinite(new) else 0.
        if self.chooser.pick([1 - probability, probability]):
            self.accepted += 1
            self.changed_ancestry += 1
            return proposed
        return current

    def _run(self):
        # Validate every reference action against this query before using it.
        node = self.model.initial()
        for action in self.reference:
            options = yield from self._options(node)
            child = next((n for n, _ in options if n.actions[-1] == action), None)
            if child is None:
                raise ValueError('Reference is incompatible with private history')
            node = child
        population = [self.model.initial()] * self.n
        weights = [1.] * self.n
        for depth in range(self.model.end):
            next_population = []
            next_weights = []
            for _ in range(self.n - 1):
                parent = population[self.chooser.pick(weights)]
                options = yield from self._options(parent)
                if options:
                    probabilities = [p for _, p in options]
                    next_population.append(options[self.chooser.pick(probabilities)][0])
                    next_weights.append(math.fsum(probabilities))
                else:
                    next_population.append(None)
                    next_weights.append(0.)
            ancestor = yield from self._ancestor(population, weights)
            options = yield from self._options(population[ancestor])
            child = next((n for n, _ in options if n.actions[-1] == self.reference[depth]), None)
            if child is None:
                raise RuntimeError('Conditional reference transition became impossible')
            next_population.append(child)
            next_weights.append(math.fsum(p for _, p in options))
            population, weights = next_population, next_weights
            self.stages += 1
            yield
        self.result = population[self.chooser.pick(weights)]

    def advance(self, seconds, max_work=1_000_000):
        if not math.isfinite(seconds) or seconds < 0 or max_work < 0:
            raise ValueError('Invalid deadline/work allowance')
        stop = time.monotonic() + seconds
        work = 0
        while self.result is None and work < max_work and time.monotonic() < stop:
            began = time.monotonic()
            try:
                next(self._iterator)
            except StopIteration:
                if self.result is None:
                    raise RuntimeError('Transition ended without a current trajectory')
            self.maximum_atomic_seconds = max(self.maximum_atomic_seconds, time.monotonic() - began)
            work += 1
        self.operations += work
        return work

    def stats(self):
        return dict(operations=self.operations, suffixSteps=self.suffix_steps,
                    proposals=self.proposals, accepted=self.accepted,
                    changedAncestry=self.changed_ancestry, stages=self.stages,
                    complete=self.result is not None,
                    maximumAtomicSeconds=self.maximum_atomic_seconds)


class ChessModel:
    """Uniform hidden legal moves, exact observation constraints, own interventions.

    The state includes repetition history and both private streams. A bounded
    rules cache stores only board-dependent facts; it never merges histories.
    """
    def __init__(self, query, library, cache_capacity=512):
        self.query = query
        self.end = len(query.observations) - 1
        self.own = dict(query.own_moves)
        self.rules = NativeRules(library)
        self.cache_capacity = cache_capacity
        self.cache = OrderedDict()
        self.batches = self.hits = 0

    def initial(self):
        return initial_history(self.query)

    def _facts(self, fen):
        if fen in self.cache:
            self.hits += 1
            self.cache.move_to_end(fen)
            return self.cache[fen]
        parent, children = self.rules.expand(fen)
        self.batches += 1
        packed = (parent.key, bool(parent.terminal), bool(parent.turn),
                  [(a, e.child.fen.decode(), e.child.white.decode(), e.child.black.decode(),
                    e.child.key, bool(e.child.terminal)) for a, e in children.items()])
        self.cache[fen] = packed
        if len(self.cache) > self.cache_capacity:
            self.cache.popitem(last=False)
        return packed

    def options(self, node):
        depth = len(node.actions)
        if depth >= self.end:
            return []
        key, terminal, turn, children = self._facts(node.current_fen)
        if terminal or not children or Counter(node.repetition_keys)[key] >= 3:
            return []
        own = turn == self.query.side
        probability = 1. if own else 1. / len(children)
        wanted = self.own[depth + 1] if own else None
        result = []
        for action, fen, white, black, key, terminal in children:
            if own and action != wanted:
                continue
            if (white if self.query.side else black) != self.query.observations[depth + 1]:
                continue
            keys = node.repetition_keys + (key,)
            needs_live = depth + 1 < self.end or self.query.live_endpoint
            if needs_live and (terminal or Counter(keys)[key] >= 3):
                continue
            child = History(fen, node.actions + (action,), node.white_views + (white,),
                            node.black_views + (black,), keys,
                            node.log_target + math.log(probability), 0.)
            result.append((child, probability))
        return result


def export_history(history):
    return dict(actions=list(history.actions), fen=history.current_fen,
                whiteViews=list(history.white_views), blackViews=list(history.black_views),
                logTarget=history.log_target, pathId=history.identity)
