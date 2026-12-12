"""Fit and score a small continuation policy with two private observations as inputs."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from math import fsum

from research.observation_planner import best


@dataclass(frozen=True)
class Plan:
    fallback_move: str | None
    test: tuple | None = None
    yes: str | None = None
    no: str | None = None

    def decision(self, reply):
        wanted = self.fallback_move
        if self.test is not None:
            step, square, symbol = self.test
            wanted = self.yes if reply.observations[step][square] == symbol else self.no
        return wanted if wanted in reply.values else reply.prior_move


def leaf(members):
    """A missing fixed action plays the public prior. Fit the gain relative to that prior."""
    gains = defaultdict(list)
    for _, reply in members:
        base = reply.values[reply.prior_move]
        for action, value in reply.values.items():
            gains[action].append(value - base)
    totals = {a: fsum(vals) for a, vals in gains.items()}
    if not totals:
        return None, 0.
    move = best(totals)
    return (move, totals[move]) if totals[move] > 1e-12 else (None, 0.)


def fit(members):
    live = [(world, reply) for world, reply in members if reply.terminal is None]
    neutral, best_gain = leaf(live)
    constant = Plan(neutral)
    tree = constant
    exact_groups = defaultdict(list)
    partitions = defaultdict(list)
    for i, (w, r) in enumerate(live):
        exact_groups[r.observations].append((w, r))
        for step, view in enumerate(r.observations):
            for square, symbol in enumerate(view):
                partitions[step, square, symbol].append(i)
    # Common views can have small legal-menu differences under special-move rules.
    # Every stored action is checked against the actual private legal menu at execution.
    exact = {view: leaf(group)[0] for view, group in exact_groups.items()}
    checked = set()
    for test, indices in sorted(partitions.items()):
        yes = frozenset(indices)
        if len(yes) == len(live) or yes in checked:
            continue
        no = frozenset(range(len(live))) - yes
        checked.update((yes, no))
        left = [live[i] for i in sorted(yes)]
        right = [live[i] for i in sorted(no)]
        if min(len({w for w, _ in left}), len({w for w, _ in right})) < 2:
            continue
        a, gain_a = leaf(left)
        b, gain_b = leaf(right)
        if gain_a + gain_b > best_gain + 1e-12:
            tree = Plan(neutral, test, a, b)
            best_gain = gain_a + gain_b
    return constant, tree, exact


def crossfit(samples):
    """Each world has equal weight and every reply to that world stays in the same fold."""
    if len(samples) < 4 or len({len(group) for group in samples}) != 1 or not samples[0]:
        raise ValueError("Need at least four equally weighted worlds with simulated replies")
    scores = defaultdict(list)
    folds = []
    for fold in range(2):
        train = [(w, r) for w, group in enumerate(samples) if w % 2 != fold for r in group]
        const, tree, exact = fit(train)
        hits = 0
        live = 0
        for w, group in enumerate(samples):
            if w % 2 != fold:
                continue
            for r in group:
                if r.terminal is not None:
                    for arm in ("constant", "tree", "lookup", "informed"):
                        scores[arm].append(r.terminal)
                    continue
                live += 1
                a = exact.get(r.observations)
                hits += r.observations in exact
                scores["constant"].append(r.values[const.decision(r)])
                scores["tree"].append(r.values[tree.decision(r)])
                scores["lookup"].append(r.values[a if a in r.values else r.prior_move])
                scores["informed"].append(max(r.values.values()))
        folds.append(dict(testFold=fold, trainWorlds=sorted({w for w, _ in train}),
                          plan=asdict(tree), constant=asdict(const), heldoutLive=live, lookupHits=hits))
    means = {arm: fsum(v)/len(v) for arm, v in scores.items()}
    assert all(v <= means["informed"] + 1e-10 for v in means.values())
    return means, folds
