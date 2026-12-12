"""Use the sealed private king posterior in the v5 counterfactual-reach pass."""
from collections import Counter
import json
import math
import os
from pathlib import Path

from benchmarks.conditional_king.policy import FEATURES, Reader, solve_weights

ENABLED = os.environ.get("FOGITOS_KING_POSTERIOR_DISABLED") != "1"
_active = None


def load_model():
    root = Path(__file__).resolve().parent
    model = json.loads((root / "king-model.json").read_text())
    if tuple(model["features"]) != FEATURES:
        raise ValueError("Incompatible king posterior feature order")
    rates = json.loads((root / "king-rates.json").read_text())["rates"]
    return model, rates


class Instrument:
    def __init__(self, white, model, rates):
        self.white = white
        self.model = model
        self.reader = Reader(white, rates)
        self.exhausted = False
        self.begin()

    def begin(self):
        self.stats = dict(solves=0, ambiguous=0, weightedPasses=0, missingTracker=self.exhausted)

    def observe(self, view):
        if self.exhausted:
            return
        try:
            self.reader.accept(view)
        except ValueError as error:
            if not str(error).startswith("private king filter exhausted at ply "):
                raise
            self.exhausted = self.stats["missingTracker"] = True

    def roots(self, boards, white):
        assert self.white == white
        self.stats["solves"] += 1
        if self.exhausted or self.reader.tracker.enemy in self.reader.seen.view:
            return None
        counts = Counter(board.king(not white) for board in boards)
        if len(counts) <= 1 or None in counts:
            return None
        self.stats["ambiguous"] += 1
        weights = solve_weights(boards, self.reader.features(counts), self.model, white)
        assert all(math.isfinite(w) and w > 0 for w in weights)
        assert math.isclose(sum(weights), len(boards))
        if max(weights) - min(weights) < 1e-10:
            return None
        return ChanceWeights(weights, self.stats)


class ChanceWeights:
    def __init__(self, weights, stats):
        self.weights = weights
        self.stats = stats
        self.last_gadget = None
        self.product = None

    def apply(self, engine, ids, white, gadget=None):
        if gadget is None:
            weights = self.weights
        else:
            # Misty replaces the gadget vector when it updates the margins.
            if gadget is not self.last_gadget:
                self.product = [w * g for w, g in zip(self.weights, gadget, strict=True)]
                self.last_gadget = gadget
            weights = self.product
        engine.equilibrium_pass_reach_weighted(ids, white, weights)
        self.stats["weightedPasses"] += 1


def begin(controller):
    global _active
    if ENABLED:
        if not hasattr(controller, "king_posterior"):
            controller.king_posterior = Instrument(controller.side, *load_model())
        _active = controller.king_posterior
        _active.begin()


def observe(text):
    if ENABLED:
        _active.observe(text)


def for_roots(boards, white):
    return _active.roots(boards, white) if ENABLED and _active else None
