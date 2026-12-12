"""Learned Maxmargin root plus the Resolve blend from Obscuro Fig. 10.

Both root learners use RM+, matching the existing Resolve implementation.
This is not the paper's predictive RM+ or a full Obscuro reproduction.
"""
from contextlib import contextmanager
import math
import os


def blended_gadget(parent):
    class DualRootGadget(parent):
        def __init__(self, gifts, *, margin=0., alpha=None):
            gifts = list(gifts)
            if not gifts or not all(math.isfinite(float(v)) for v in gifts):
                raise ValueError('Finite nonempty alternate values required')
            if not math.isfinite(margin):
                raise ValueError('Finite margin required')
            if alpha is not None:
                alpha = list(alpha)
                if len(alpha) != len(gifts) or not all(math.isfinite(a) and a > 0 for a in alpha):
                    raise ValueError('Fully mixed finite Resolve prior required')
            super().__init__(gifts, margin=margin, alpha=alpha)
            self.maxmargin_regrets = [0.] * self.n_worlds
            self.updates = 0
            self.blended_updates = 0
            self.minimum_resolve_mass = 1.

        def maxmargin_policy(self):
            total = sum(self.maxmargin_regrets)
            return ([r/total for r in self.maxmargin_regrets] if total > 0
                    else [1./self.n_worlds] * self.n_worlds)

        def update(self, world_opp_values):
            values = [float(v) for v in world_opp_values]
            if len(values) != self.n_worlds or not all(math.isfinite(v) for v in values):
                raise ValueError('Finite value for every opponent root required')
            # Opponent chooses the largest (opponent value - alternate value),
            # equivalently the smallest margin in our convention.
            utility = [v-g for v, g in zip(values, self._gift)]
            prior = self.maxmargin_policy()
            expected = sum(p*u for p, u in zip(prior, utility))
            updated = [max(0., r+u-expected) for r, u in zip(self.maxmargin_regrets, utility)]
            super().update(values)
            self.maxmargin_regrets = updated
            self.updates += 1
            follow = self.follow_probs()
            self.blended_updates += max(follow) < 1.-1e-12
            self.minimum_resolve_mass = min(self.minimum_resolve_mass,
                sum(a*p for a, p in zip(self._alpha, follow)))

        def world_weights(self):
            follow = self.follow_probs()
            pmax = max(follow)
            maxmargin = self.maxmargin_policy()
            # Deliberately not normalized: Resolve's exits have no gradient.
            return [pmax*a*p+(1.-pmax)*m
                    for a, p, m in zip(self._alpha, follow, maxmargin)]

    return DualRootGadget


@contextmanager
def root_rule(mode):
    """Modes: off (exact parent), resolve (unboosted ablation), dual (candidate)."""
    if mode == 'off':
        yield []
        return
    if mode not in ('resolve', 'dual'):
        raise ValueError(mode)
    from fow_chess.cfr import gt_cfr
    parent = gt_cfr.ResolveGadget
    saved = {k:os.environ.get(k) for k in ('FOW_GADGET_SEVERITY_BOOST', 'FOW_GADGET_MM_SWITCH')}
    instances = []
    base = blended_gadget(parent) if mode == 'dual' else parent

    class Observed(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            instances.append(self)

    # The declared candidate replaces the complete root weighting rule. Leaving
    # the heuristic severity boost enabled would distort the Maxmargin game.
    os.environ['FOW_GADGET_SEVERITY_BOOST'] = '0'
    os.environ['FOW_GADGET_MM_SWITCH'] = '0'
    gt_cfr.ResolveGadget = Observed
    try:
        yield instances
    finally:
        gt_cfr.ResolveGadget = parent
        for k, value in saved.items():
            if value is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = value
