"""Score our known piece layouts from a hypothetical defender's private transcript."""
from pathlib import Path

import numpy as np

from benchmarks.v6_simulated_belief.data import Sightings, ENEMY, canonical
from benchmarks.v6_tactical_sampler.cpu_model import Forecast


class PlacementOdds:
    def __init__(self, model: Path):
        self.models = [Forecast(model / f'{i}.npz') for i in range(2)]

    def score(self, memory: Sightings, ply, defender_white, attacker_views):
        """All alternatives in this group must leave the same defender input.

        Only the attacker's own pieces enter the placement. The scores precede
        v7's reservoir, uniform mixture, tactical swaps and carried-root gadget.
        """
        x = memory.pack(ply)
        hidden = np.flatnonzero(x[0] == 13)
        p = sum(model(x) for model in self.models) * .5
        boards = np.stack([ENEMY[canonical(v, defender_white)] for v in attacker_views])
        return np.log(p[hidden, boards[:, hidden]].clip(1e-9, 1)).sum(axis=1) / 4
