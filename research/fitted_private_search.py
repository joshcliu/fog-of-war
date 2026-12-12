"""Share move-value estimates across private histories using simulated training targets."""
from copy import copy, deepcopy
from pathlib import Path

import numpy as np

from research.observable_goal_player import features
from research.private_action_returns import History


def state_vector(history, encoder):
    learned = encoder.states(history.view, history.memory[:64], True, history.ply)[0]
    counts = np.bincount(history.view, minlength=14) / 16
    return np.r_[learned, counts, min(1., history.ply / 120)].astype(np.float32)


class FittedSeat:
    def __init__(self, white, encoder, seed, basis_seed, settings, checkpoint=None):
        self.history = History(white)
        self.encoder = encoder
        self.rng = np.random.default_rng(seed)
        self.basis_seed = basis_seed
        self.hidden = settings["features"]
        self.temperature = settings["temperature"]
        self.projection = None
        self.weights = None
        if checkpoint:
            with np.load(Path(checkpoint), allow_pickle=False) as f:
                assert int(f["seed"]) == basis_seed
                self.weights = f["weights"].copy()

    def fork(self):
        other = copy(self)
        other.history = deepcopy(self.history)
        other.rng = deepcopy(self.rng)
        return other

    def menu(self):
        h = self.history
        moves = sorted(h.tracker.legal_moves(), key=lambda m: m.uci())
        _, act, prior, certain = features(h, self.encoder, moves, 0)
        state = state_vector(h, self.encoder)
        width = len(self.encoder.w["bias"])
        x = np.column_stack((np.broadcast_to(state,(len(moves),len(state))), act,
                             act[:,:width] * state[:width], np.clip(prior,-12,0)/6))
        x = np.asarray(x, dtype=np.float32)
        if self.projection is None:
            random = np.random.default_rng(self.basis_seed)
            self.projection = (random.standard_normal((x.shape[1], self.hidden)) / np.sqrt(x.shape[1])).astype(np.float32)
        shared = np.maximum(0., x @ self.projection)
        x = np.column_stack((x, shared, np.ones(len(x),dtype=np.float32)))
        allowed = np.flatnonzero(~certain)
        if not len(allowed):
            allowed = np.arange(len(moves))
        return moves, state, x, prior, allowed

    def select(self, x, prior, allowed):
        ranks = prior if self.weights is None else prior + (x @ self.weights).clip(0,1) / self.temperature
        order = allowed[np.argsort(-ranks[allowed],kind="stable")[:3]]
        mass = np.array([.80,.14,.06])[:len(order)]
        return int(self.rng.choice(order,p=mass/mass.sum()))

    def choose(self):
        moves, _, x, prior, allowed = self.menu()
        return moves[self.select(x, prior, allowed)], moves


def fork_defender(seat):
    if isinstance(seat, FittedSeat):
        return seat.fork()
    other = copy(seat)
    other.history = deepcopy(seat.history)
    if seat.policy is not None:
        other.policy = copy(seat.policy)
        other.policy.rng = deepcopy(seat.policy.rng)
    return other
