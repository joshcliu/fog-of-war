"""Opt-in exact private-transcript lookahead; no learned or heuristic pruning.

When reconstructing a hidden opponent move, the next *recorded* own action and
its observation may already be available in the query transcript. A branch
incompatible with those cannot lead to any valid target-endpoint history. Check
that deterministic extension before drawing/resampling a particle. This changes
the proposal support, not the set of valid full histories or the target prior.
No future observation beyond the immutable query endpoint is consulted.
"""
from collections import Counter
import chess
from research.history_particles import (HistorySampler,FowBoard,fow_moves,
    observation,outcome,position_key)


class LookaheadHistorySampler(HistorySampler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.lookahead_trials=0
        self.lookahead_rejections=0

    def _trial(self):
        task=self.pending
        before=len(task['compatible'])
        super()._trial()
        if len(task['compatible'])==before or task['own'] or self.depth+2>=len(self.query.observations):
            return
        self.lookahead_trials+=1
        _,next_fen,keys=task['compatible'][-1]
        board=FowBoard(next_fen)
        own_move=chess.Move.from_uci(self.own[self.depth+2])
        valid=outcome(board,Counter(keys)) is None and own_move in fow_moves(board)
        if valid:
            board.push(own_move)
            valid=observation(board,self.query.side)==self.query.observations[self.depth+2]
            # Any internal endpoint must permit the next recorded move; final
            # terminal endpoints are allowed only when explicitly declared.
            needs_live=self.depth+2<len(self.query.observations)-1 or self.query.live_endpoint
            if valid and needs_live:
                valid=outcome(board,Counter(keys+(position_key(board),))) is None
        if not valid:
            task['compatible'].pop()
            self.lookahead_rejections+=1

    def export(self):
        value=super().export()
        value['lookahead']=dict(trials=self.lookahead_trials,rejected=self.lookahead_rejections,
            maximumObservedPly=len(self.query.observations)-1,
            targetUnchanged=True,exactFutureOwnIntervention=True)
        return value
