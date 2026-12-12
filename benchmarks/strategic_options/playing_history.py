"""Own one private king-history filter and one pending contingent plan per game."""
import json
from time import monotonic
from option_policy import Options,Player
from weighted_options import root_weights,weighted_solver
from benchmarks.conditional_king.policy import FEATURES
from benchmarks.king_posterior.runtime import Instrument


class HistoryPlayer:
    def __init__(self,root,side):
        with (root/'options-king-model.json').open() as f:
            model=json.load(f)
        with (root/'options-king-rates.json').open() as f:
            rates=json.load(f)['rates']
        assert tuple(model['features'])==FEATURES
        self.instrument=Instrument(side,model,rates)
        self.engine=Options(root/'options.so',root/'options-odds.json',root/'options-head.json')
        self.player=Player(self.engine)
        self.ply=-1

    @property
    def pending(self):
        return self.player.pending

    @pending.setter
    def pending(self,value):
        self.player.pending=value

    def choose(self,row,prior_move,observations,end):
        start=monotonic()
        for view in observations:
            self.instrument.observe(view)
            self.ply+=1
        assert self.ply==row['ply']
        self.player.options=self.engine
        weights=None
        if row['roots'] and self.pending is None and 16<=row['ply']<=95:
            weights=root_weights(self.instrument,row['roots'])
            self.player.options=weighted_solver(self.engine,weights)
        report=self.player.choose(row,prior_move,observations,end)
        report.update(historyPly=self.ply,historyUnavailable=self.instrument.exhausted,
                      maximumWorldWeight=max(weights) if weights else None,seconds=monotonic()-start)
        return report
