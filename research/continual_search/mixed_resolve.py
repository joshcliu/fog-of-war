"""Resolve/Maxmargin root controller (Obscuro Appendix B, Figure 10).

The group prior belongs to the opponent's root choice, NOT to chance. Chance
selects a history within that group. Regrets are fresh for each new subgame.
This prototype updates both core players and gadgets from one fixed profile;
it does not claim the paper's alternating schedule or reach-gift guarantee.
"""
import copy
import math

from research.continual_search.entry_model import Entry


class PredictiveRM:
    def __init__(self, size):
        self.regret = [0.] * size
        self.last = [0.] * size

    def strategy(self):
        weights = [max(0., r + d) for r, d in zip(self.regret, self.last)]
        total = math.fsum(weights)
        return [w / total for w in weights] if total else [1. / len(weights)] * len(weights)

    def update(self, utilities, probabilities):
        baseline = math.fsum(p * v for p, v in zip(probabilities, utilities))
        delta = [v - baseline for v in utilities]
        self.regret = [max(0., r + d) for r, d in zip(self.regret, delta)]
        self.last = delta
        return delta


class MixedResolve:
    def __init__(self, record, mapping):
        self.side = record['side']
        self.groups = copy.deepcopy(record['groups'])
        rows = self.groups
        if not rows or any(not r['supported'] for r in rows):
            raise ValueError('Nonempty supported boundary required')
        keys = [r['information'] for r in rows]
        if len(set(keys)) != len(keys):
            raise ValueError('Repeated opponent information group')
        self.alpha = [r['groupChance'] for r in rows]
        if any(not math.isfinite(a) or not 0 < a <= 1 for a in self.alpha) or not math.isclose(math.fsum(self.alpha), 1., abs_tol=1e-12):
            raise ValueError('Strictly positive normalized Resolve prior required')
        for row in rows:
            q = row['conditionalChance']
            if not q or len(q) != len(row['roots']) or any(not math.isfinite(p) or p < 0 for p in q) or not math.isclose(math.fsum(q), 1., abs_tol=1e-12):
                raise ValueError('Normalized conditional chance per group required')
            if not math.isfinite(row['opponentExitValue']) or not -1 <= row['opponentExitValue'] <= 1:
                raise ValueError('Invalid exit value')
        self.roots = [mapping[r] for row in rows for r in row['roots']]
        if len(set(self.roots)) != len(self.roots):
            raise ValueError('History mapping must be injective')
        self.chance = [q for row in rows for q in row['conditionalChance']]
        self.resolve = [PredictiveRM(2) for _ in rows]
        self.maxmargin = PredictiveRM(len(rows))

    def profile(self):
        resolve = [r.strategy() for r in self.resolve]
        maximum = max(p[0] for p in resolve)
        margin = self.maxmargin.strategy()
        weights = [maximum * a * p[0] + (1. - maximum) * m
                   for a, p, m in zip(self.alpha, resolve, margin)]
        mass = math.fsum(weights)
        if not 0 < mass <= 1. + 1e-12:
            raise ValueError('Mixed root entry must have positive, at most unit mass')
        return dict(resolve=resolve, maxmargin=margin, pMax=maximum,
                    weights=weights, mass=mass)

    def entries(self, epoch):
        if not epoch:
            raise ValueError('Search identity required')
        state = self.profile(); result = {}; offset = 0
        for row, w in zip(self.groups, state['weights']):
            # The opponent remembers its selected group; duplicate boards with
            # distinct private histories remain distinct history occurrences.
            seq = ((f'{epoch}:mixed-root', row['information']),)
            for q in row['conditionalChance']:
                root = self.roots[offset]; offset += 1
                result[root] = Entry(q, 1. if self.side else w, w if self.side else 1.,
                                     () if self.side else seq, seq if self.side else ())
        return result

    def step(self, engine):
        old = self.profile()
        entrance = [w for row, w in zip(self.groups, old['weights']) for _ in row['roots']]
        white = engine.equilibrium_pass_continual(self.roots, self.side, self.chance, entrance)
        # Native returns pre-update values, so gadgets and both players use the
        # same profile. An exit offset is constant within each group's core;
        # it cancels in core regrets, but MUST enter both root optimizers.
        margins = []; offset = 0
        for row in self.groups:
            n = len(row['roots'])
            follow = math.fsum(q * v * (-1 if self.side else 1)
                              for q, v in zip(row['conditionalChance'], white[offset:offset+n]))
            margins.append(follow - row['opponentExitValue']); offset += n
        rd = [r.update([v, 0.], p) for r, v, p in zip(self.resolve, margins, old['resolve'])]
        md = self.maxmargin.update(margins, old['maxmargin'])
        return dict(profile=old, opponentMargins=margins, resolveDeltas=rd, maxmarginDeltas=md)
