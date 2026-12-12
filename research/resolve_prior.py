"""Positive finite-root Resolve prior; no bot hooks or model selection.

Likelihood belongs to a placement, not a FEN variant or blueprint reach.
This compiler preserves the ordered root identity and private endpoint so a
caller cannot accidentally reuse weights after filtering/reordering the tree.
"""
from collections import Counter
from dataclasses import dataclass
import math
import time


def check(deadline, clock):
    if deadline is not None and clock() >= deadline:
        raise TimeoutError('Resolve prior deadline')


@dataclass(frozen=True)
class ResolvePrior:
    roots: tuple[str, ...]
    endpoint: str
    alpha: tuple[float, ...]
    distinct_placements: int
    uniform_fraction: float

    def for_roots(self, roots, endpoint):
        if tuple(roots) != self.roots or endpoint != self.endpoint:
            raise ValueError('Resolve prior root order or private endpoint changed')
        return self.alpha


def build_prior(roots, placements, log_scores, *, endpoint, scored_endpoint,
                uniform_fraction=0.5, deadline=None, clock=time.monotonic):
    """Compile atomically, splitting learned placement mass across FEN variants.

    ``roots`` are unique full-state identifiers in solver order. ``placements``
    are 64-byte enemy-piece encodings (0 empty; 1..6 piece type), in model order.
    ``log_scores`` supplies one finite joint log likelihood per distinct
    placement. The caller must bind the scorer to the same private endpoint;
    this function validates that binding, not historical reachability.

    The uniform fraction must be positive. At 1 the prior is uniform but input
    validation still applies; default-off bot parity belongs to the integration.
    No array or caller-owned state is mutated on success or interruption.
    """
    check(deadline, clock)
    roots, placements = tuple(roots), tuple(placements)
    n = len(roots)
    if not n or len(placements) != n:
        raise ValueError('Need matching nonempty roots and placements')
    if any(not isinstance(x, str) or not x for x in roots) or len(set(roots)) != n:
        raise ValueError('Root identifiers must be unique nonempty strings')
    if not isinstance(endpoint, str) or not endpoint or endpoint != scored_endpoint:
        raise ValueError('Private scoring endpoint mismatch')
    mixture = float(uniform_fraction)
    if not math.isfinite(mixture) or not 0 < mixture <= 1:
        raise ValueError('Need a positive uniform fraction no greater than one')
    counts = Counter()
    for placement in placements:
        check(deadline, clock)
        if not isinstance(placement, bytes) or len(placement) != 64 or max(placement) > 6:
            raise ValueError('Malformed enemy placement')
        counts[placement] += 1
    if set(log_scores) != set(counts):
        raise ValueError('Score keys must match distinct placements exactly')
    scores = {key: float(log_scores[key]) for key in counts}
    if not all(math.isfinite(value) for value in scores.values()):
        raise ValueError('Nonfinite placement likelihood')
    maximum = max(scores.values())
    mass = {}
    for key, value in scores.items():
        check(deadline, clock)
        mass[key] = math.exp(value - maximum)
    total = math.fsum(mass.values())
    alpha = tuple(mixture/n + (1-mixture)*mass[key]/total/counts[key]
                  for key in placements)
    if not all(math.isfinite(a) and a > 0 for a in alpha):
        raise FloatingPointError('Invalid positive Resolve prior')
    if not math.isclose(math.fsum(alpha), 1., rel_tol=0., abs_tol=1e-12):
        raise FloatingPointError('Resolve prior is not normalized')
    check(deadline, clock)
    return ResolvePrior(roots, endpoint, alpha, len(counts), mixture)
