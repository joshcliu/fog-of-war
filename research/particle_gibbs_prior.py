"""Optional full-history opponent target for the frozen PGAS kernel.

The policy only observes the hypothetical enemy's private history. Its frozen
50/50 learned/uniform mixture is an assumed opponent model, not true reach.
No playing bot imports this component.
"""
from dataclasses import replace
import math

from research.particle_gibbs import ChessModel


class ModeledChess(ChessModel):
    def __init__(self, *args, prior=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.prior = prior

    def options(self, node):
        options = super().options(node)
        if not options or self.prior is None:
            return options
        _, _, turn, children = self._facts(node.current_fen)
        if turn == self.query.side:
            return options
        legal = tuple(sorted(row[0] for row in children))
        probabilities = self.prior.probabilities(self.query, node, legal)
        assert tuple(probabilities) == legal
        assert abs(math.fsum(probabilities.values())-1) < 1e-10
        assert min(probabilities.values()) >= .5/len(legal)-1e-12
        return [(replace(child, log_target=child.log_target+math.log(probabilities[child.actions[-1]])+
                         math.log(len(legal))), probabilities[child.actions[-1]]) for child, _ in options]
