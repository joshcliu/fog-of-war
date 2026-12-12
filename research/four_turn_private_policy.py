"""Private policies that can keep one sampled strategy for four consecutive own turns."""
import json
from pathlib import Path
import numpy as np


def log_probabilities(x, axis=-1):
    return x - np.logaddexp.reduce(x, axis=axis, keepdims=True)


class FourTurnPolicy:
    def __init__(self, path):
        artifact = json.loads(Path(path).read_text())
        self.persistent = artifact["persistent"]
        self.weights = {k: np.asarray(v, dtype=np.float64) for k, v in artifact["weights"].items()}

    def start(self, state):
        w = self.weights
        return log_probabilities(state @ w["mix.weight"].T + w["mix.bias"])

    def experts(self, menu):
        w = self.weights
        hidden = np.maximum(0, menu.features @ w["hidden.weight"].T+w["hidden.bias"])
        offsets = hidden @ w["scores.weight"].T+w["scores.bias"]
        return log_probabilities(menu.prior[:, None]+offsets, axis=0)


class PlanActor:
    """One instance per private simulated player. Sample its plan without seeing future views."""
    def __init__(self, policy, rng):
        self.policy = policy
        self.rng = rng
        self.turn = 0
        self.option = None

    def choose(self, state, menu):
        if self.turn == 0:
            self.start_logp = self.policy.start(state)
        if self.turn == 0 or not self.policy.persistent:
            p = np.exp(self.start_logp)
            self.option = self.rng.choice(len(p), p=p/p.sum())
        logp = self.policy.experts(menu)[:, self.option]
        p = np.exp(logp)
        self.turn = (self.turn+1) % 4
        return int(self.rng.choice(len(p), p=p/p.sum()))
