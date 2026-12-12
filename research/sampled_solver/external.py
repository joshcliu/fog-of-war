"""Alternating ordinary CFR and external sampling on a fixed perfect-recall game.

This is a diagnostic solver, not a Misty controller. Chance occurs at the roots.
The updating player enumerates actions; the other player's pure policy is drawn
once per pass (one action per information set, shared by all its occurrences).
"""
import math
import random

from research.sampled_solver.finite import regret_policy


class LazyProfile(dict):
    def __init__(self, regrets):
        super().__init__()
        self.regrets = regrets

    def __missing__(self, info):
        row = regret_policy(self.regrets[info])
        self[info] = row
        return row


def draw(probabilities, rng):
    target = rng.random()
    cumulative = 0.
    for a, p in enumerate(probabilities):
        cumulative += p
        if target < cumulative:
            return a
    # Floating-point roundoff only; never return a zero-probability last action.
    return max(a for a, p in enumerate(probabilities) if p > 0.)


def dense_deltas(game, profile, side):
    """Updater regrets plus non-updater's chance-weighted own-reach average.

    The sum of chance weights over occurrences of an information set is a fixed
    positive constant. Perfect recall makes own reach identical at all those
    occurrences, so that constant cancels in average-strategy normalization.
    """
    regret = {}
    average = {}
    visits = 0

    def walk(n, other_reach, chance):
        nonlocal visits
        visits += 1
        row = game.nodes[n]
        if not row['children']:
            return row['whiteValue'] * (1 if side else -1)
        info = str(row['info'])
        p = profile[info]
        updating = row['owner'] == side
        values = [walk(c, other_reach if updating else other_reach * s, chance)
                  for s, c in zip(p, row['children'])]
        value = math.fsum(s * v for s, v in zip(p, values))
        target = regret if updating else average
        delta = target.setdefault(info, [0.] * len(p))
        for a, s in enumerate(p):
            delta[a] += chance * other_reach * (values[a] - value if updating else s)
        return value

    for w, root in zip(game.weights, game.roots):
        walk(root, 1., w)
    return regret, average, visits


def sampled_deltas(game, profile, side, root_index, root_probability, rng=None, pure=None):
    """One frozen-profile external-sampling pass, before nonlinear updates.

    Chance correction is target root weight / draw probability. Opponent-action
    draws use their actual strategy, so no opponent-reach multiplier is needed.
    Average the NON-updating player at each visited occurrence. In expectation
    this equals chance * own reach * strategy, not opponent-weighted averaging.
    `pure` supplies a complete opponent pure strategy for exhaustive tests.
    """
    if not 0 < root_probability <= 1 or not math.isfinite(root_probability):
        raise ValueError('Invalid root sampling probability')
    if not 0 <= root_index < len(game.roots):
        raise ValueError('Invalid sampled root')
    if pure is None and rng is None:
        raise ValueError('Sampling requires an RNG or an explicit pure policy')
    scale = game.weights[root_index] / root_probability
    regret = {}
    average = {}
    choices = {}
    visits = 0

    def walk(n):
        nonlocal visits
        visits += 1
        row = game.nodes[n]
        if not row['children']:
            return row['whiteValue'] * (1 if side else -1)
        info = str(row['info'])
        p = profile[info]
        if row['owner'] != side:
            if info not in choices:
                choices[info] = pure[info] if pure is not None else draw(p, rng)
            a = choices[info]
            if not 0 <= a < len(p) or p[a] <= 0:
                raise ValueError('Impossible sampled opponent action')
            delta = average.setdefault(info, [0.] * len(p))
            for j, s in enumerate(p):
                delta[j] += scale * s
            return walk(row['children'][a])
        values = [walk(c) for c in row['children']]
        value = math.fsum(s * v for s, v in zip(p, values))
        delta = regret.setdefault(info, [0.] * len(p))
        for a, v in enumerate(values):
            delta[a] += scale * (v - value)
        return value

    walk(game.roots[root_index])
    return regret, average, visits


class AlternatingSolver:
    def __init__(self, game, seed, sampled=False):
        self.game = game
        self.rng = random.Random(seed)
        self.sampled = sampled
        self.regret = {i: [0.] * len(keys) for i, (_, keys) in game.infos.items()}
        self.average = {i: [0.] * len(keys) for i, (_, keys) in game.infos.items()}
        self.visits = 0
        self.iterations = 0
        self.passes = [0, 0]

    def step(self):
        # A complete alternating round is the publication/checkpoint boundary.
        for side in (True, False):
            profile = LazyProfile(self.regret)
            if self.sampled:
                k = draw(self.game.weights, self.rng)
                dr, da, visits = sampled_deltas(self.game, profile, side, k,
                                               self.game.weights[k], self.rng)
            else:
                dr, da, visits = dense_deltas(self.game, profile, side)
            for target, increments in ((self.regret, dr), (self.average, da)):
                for i, row in increments.items():
                    for a, value in enumerate(row):
                        target[i][a] += value
            self.visits += visits
            self.passes[int(side)] += 1
        self.iterations += 1

    def average_profile(self):
        result = {}
        for i, row in self.average.items():
            total = math.fsum(row)
            result[i] = [v / total for v in row] if total else [1. / len(row)] * len(row)
            if any(not math.isfinite(v) or v < 0 for v in result[i]):
                raise ValueError('Invalid average strategy')
        return result
