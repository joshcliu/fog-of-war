"""Independent finite-tree CFR reference and root-sampled variant.

Ordinary regret matching, simultaneous updates, explicit average strategies.
No predictive update, clipping of cumulative regret, gadget, or PUCT state.
Input trees contain private information sets; leaf utilities are WHITE values.
"""
from collections import defaultdict
import math
import random


class Game:
    def __init__(self, tree, weights=None):
        self.nodes = {int(k): v for k, v in tree['nodes'].items()}
        self.roots = list(tree['roots'])
        self.weights = list(weights if weights is not None else tree['weights'])
        if len(self.weights) != len(self.roots) or not self.roots:
            raise ValueError('Root/weight mismatch')
        if any(not math.isfinite(w) or w <= 0 for w in self.weights):
            raise ValueError('Positive root chance required')
        total = math.fsum(self.weights); self.weights = [w / total for w in self.weights]
        self.infos = {}; self.members = defaultdict(list); self.root_sizes = []
        seen = set(); recall = {}

        def validate(n, histories):
            if n in seen:
                raise ValueError('History occurrences overlap or cycle')
            seen.add(n); row = self.nodes[n]; children = row['children']
            if not children:
                if not math.isfinite(row['whiteValue']):
                    raise ValueError('Nonfinite frontier')
                return 1
            owner = row['owner']; info = str(row['info']); keys = tuple(row['keys'])
            if not isinstance(owner, bool) or len(keys) != len(children) or len(set(keys)) != len(keys):
                raise ValueError('Invalid action/owner')
            signature = (owner, keys)
            if info in self.infos and self.infos[info] != signature:
                raise ValueError('Information set has different owner/actions')
            self.infos[info] = signature; self.members[info].append(n)
            own_history = histories[int(owner)]
            if info in recall and recall[info] != own_history:
                raise ValueError('Imperfect recall in finite graph: ' + info)
            recall[info] = own_history
            size = 1
            for key, child in zip(keys, children):
                new = list(histories); new[int(owner)] = own_history + ((info, key),)
                size += validate(child, new)
            return size

        for root in self.roots:
            self.root_sizes.append(validate(root, [(), ()]))
        if seen != set(self.nodes):
            raise ValueError('Unreachable nodes')

    def uniform(self):
        return {i: [1. / len(keys)] * len(keys) for i, (_, keys) in self.infos.items()}

    def saved_profile(self):
        result = {}
        for i, ns in self.members.items():
            p = self.nodes[ns[0]]['probabilities']
            if any(self.nodes[n]['probabilities'] != p for n in ns):
                raise ValueError('Saved strategy differs within information set')
            if any(not math.isfinite(x) or x < 0 for x in p) or not math.isclose(math.fsum(p), 1., abs_tol=1e-10):
                raise ValueError('Invalid saved strategy')
            result[i] = list(p)
        return result

    def value(self, profile):
        def walk(n):
            row = self.nodes[n]
            if not row['children']:
                return row['whiteValue']
            return math.fsum(p * walk(c) for p, c in zip(profile[str(row['info'])], row['children']))
        return math.fsum(w * walk(n) for w, n in zip(self.weights, self.roots))

    def best_response(self, profile, side):
        """Exact information-set best response; never choose per hidden world."""
        reach = {}
        def forward(n, r):
            reach[n] = r; row = self.nodes[n]
            if row['children']:
                for p, c in zip(profile[str(row['info'])], row['children']):
                    forward(c, r if row['owner'] == side else r * p)
        for w, n in zip(self.weights, self.roots):
            forward(n, w)
        policies = {}; values = {}; active = set()
        def solve(i):
            if i in policies:
                return policies[i]
            if i in active:
                raise ValueError('Best-response information dependency cycle')
            active.add(i)
            scores = [0.] * len(self.infos[i][1])
            for n in self.members[i]:
                for a, c in enumerate(self.nodes[n]['children']):
                    scores[a] += reach[n] * backward(c)
            choice = max(range(len(scores)), key=lambda a: (scores[a], -a))
            policies[i] = choice; active.remove(i)
            return choice
        def backward(n):
            if n in values:
                return values[n]
            row = self.nodes[n]
            if not row['children']:
                v = row['whiteValue'] * (1 if side else -1)
            elif row['owner'] == side:
                v = backward(row['children'][solve(str(row['info']))])
            else:
                v = math.fsum(p * backward(c) for p, c in zip(profile[str(row['info'])], row['children']))
            values[n] = v
            return v
        value = math.fsum(w * backward(n) for w, n in zip(self.weights, self.roots))
        best = {i: ([float(a == policies[i]) for a in range(len(keys))] if i in policies else list(profile[i]))
                for i, (_, keys) in self.infos.items()}
        checked = self.value(best) * (1 if side else -1)
        if not math.isclose(value, checked, abs_tol=1e-10):
            raise ValueError('Best-response policy/value mismatch')
        return value, best

    def gap(self, profile):
        white, _ = self.best_response(profile, True)
        black, _ = self.best_response(profile, False)
        gap = white + black
        if gap < -1e-10:
            raise ValueError('Negative exact Nash gap')
        return max(0., gap)


def regret_policy(regret):
    positive = [max(0., r) for r in regret]; total = math.fsum(positive)
    return [r / total for r in positive] if total else [1. / len(regret)] * len(regret)


def increments(game, profile, selected=None, probability=1.):
    """Return frozen-profile raw deltas before any nonlinear optimizer update.

    Average-strategy accumulation is own reach summed over history occurrences.
    Perfect recall makes this a fixed multiplicity per information set, which
    cancels on normalization. Root sampling corrects this sum separately from
    counterfactual regrets: average weights do not include opponent/chance reach.
    """
    regret = {}; average = {}; visits = 0
    if not math.isfinite(probability) or probability <= 0 or probability > 1:
        raise ValueError('Invalid sampling probability')
    if selected is None and probability != 1:
        raise ValueError('Dense pass must have unit sampling probability')
    scale = 1. / probability
    def walk(n, wr, br, chance):
        nonlocal visits
        visits += 1; row = game.nodes[n]
        if not row['children']:
            return row['whiteValue']
        info = str(row['info']); owner = row['owner']; p = profile[info]
        values = [walk(c, wr * s if owner else wr, br if owner else br * s, chance)
                  for s, c in zip(p, row['children'])]
        value = math.fsum(s * v for s, v in zip(p, values))
        r = regret.setdefault(info, [0.] * len(p)); a = average.setdefault(info, [0.] * len(p))
        cf = chance * (br if owner else wr) * scale * (1 if owner else -1)
        own = (wr if owner else br) * scale
        for j, (s, v) in enumerate(zip(p, values)):
            r[j] += cf * (v - value); a[j] += own * s
        return value
    indices = range(len(game.roots)) if selected is None else [selected]
    for k in indices:
        walk(game.roots[k], 1., 1., game.weights[k])
    return regret, average, visits


class Solver:
    def __init__(self, game, seed, sampled=False):
        self.game = game; self.sampled = sampled; self.rng = random.Random(seed)
        self.regret = {i: [0.] * len(keys) for i, (_, keys) in game.infos.items()}
        self.average = {i: [0.] * len(keys) for i, (_, keys) in game.infos.items()}
        self.visits = 0; self.iterations = 0

    def step(self, selected=None):
        # Lazy per-pass strategy lookup avoids a full-information-set scan in
        # sampled mode. Deltas are committed only after the entire traversal.
        regrets = self.regret
        class Profile(dict):
            def __missing__(self, key):
                p = regret_policy(regrets[key]); self[key] = p; return p
        profile = Profile(); q = 1.
        if self.sampled:
            selected = self.rng.randrange(len(self.game.roots)) if selected is None else selected
            q = 1. / len(self.game.roots)
        elif selected is not None:
            raise ValueError('Root supplied to dense solver')
        dr, da, visits = increments(self.game, profile, selected, q)
        for i, row in dr.items():
            for j, v in enumerate(row):
                self.regret[i][j] += v; self.average[i][j] += da[i][j]
        self.visits += visits; self.iterations += 1

    def average_profile(self):
        result = {}
        for i, a in self.average.items():
            total = math.fsum(a)
            result[i] = [v / total for v in a] if total else [1. / len(a)] * len(a)
            if any(not math.isfinite(v) or v < 0 for v in result[i]) or not math.isclose(math.fsum(result[i]), 1., abs_tol=1e-10):
                raise ValueError('Invalid average strategy')
        return result
