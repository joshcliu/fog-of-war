"""Four-turn private policies with trajectory gradients for terminal-reward self-play."""
import numpy as np

from research.four_turn_private_policy import FourTurnPolicy


def distribution(logits):
    weights = np.exp(logits - logits.max())
    if not np.isfinite(weights).all():
        raise ValueError("Nonfinite private policy")
    return weights / weights.sum()


class TerminalPlanPlayer:
    def __init__(self, weights, rng, *, learn=False):
        self.w = weights
        self.rng = rng
        self.option = None
        self.turn = 0
        self.grad = {k: np.zeros_like(v) for k,v in weights.items()} if learn else None

    def choose(self, state, menu):
        w = self.w
        if self.turn == 0:
            mix = distribution(w["mix.weight"] @ state + w["mix.bias"])
            self.option = int(self.rng.choice(len(mix), p=mix))
            if self.grad is not None:
                derivative = -mix
                derivative[self.option] += 1.
                self.grad["mix.bias"] += derivative
                self.grad["mix.weight"] += np.outer(derivative, state)
        self.turn = (self.turn+1) % 4
        k = self.option
        hidden = np.maximum(0., menu.features @ w["hidden.weight"].T + w["hidden.bias"])
        # A square attacker is certain only if the private projection has a clear visible ray.
        allowed = np.flatnonzero(~menu.certain)
        if len(allowed) == 0:
            allowed = np.arange(len(menu.prior))
        logits = menu.prior + hidden @ w["scores.weight"][k] + w["scores.bias"][k]
        p = distribution(logits[allowed])
        index = int(self.rng.choice(len(allowed), p=p))
        if self.grad is not None:
            derivative = -p
            derivative[index] += 1.
            active = hidden[allowed]
            self.grad["scores.weight"][k] += derivative @ active
            # scores.bias adds the same constant to every move and its gradient is zero.
            propagated = (derivative[:,None]*w["scores.weight"][k])*(active>0.)
            self.grad["hidden.weight"] += propagated.T @ menu.features[allowed]
            self.grad["hidden.bias"] += propagated.sum(axis=0)
        return int(allowed[index])


def load(path):
    model = FourTurnPolicy(path)
    if not model.persistent:
        raise ValueError("A persistent proposal model is required")
    return model.weights
