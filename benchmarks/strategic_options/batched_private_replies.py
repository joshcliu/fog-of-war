"""Evaluate independent opponent information sets in batches inside the two-stage planner."""
from itertools import islice
from time import monotonic

import chess
import numpy as np
import torch

from benchmarks.strategic_options.wide_policy_reuse import Reuse
from research.joint_history_player import PrivateHistory


class BatchedReuse(Reuse):
    batch_size = 8

    def choose(self, row, views, actions, roots, deadline, validate=False):
        self.pending = {}
        self.deadline = deadline
        self.opponent_white = row["ply"] % 2 == 1
        try:
            return super().choose(row, views, actions, roots, deadline, validate)
        finally:
            self.pending.clear()

    def expand(self, fen, view, action):
        data = super().expand(fen, view, action)
        if isinstance(data, tuple):
            _, views, edges = data
            menu = tuple(sorted(e.move.decode() for e in edges))
            self.pending[(self.opponent_white,views,menu)] = None
        return data

    @torch.inference_mode()
    def response(self, white, views, rows, cache):
        if self.pending:
            assert white==self.opponent_white
            unseen = (key for key in self.pending if key not in cache)
            while batch := list(islice(unseen,self.batch_size)):
                if monotonic() >= self.deadline:
                    raise TimeoutError
                inputs = []
                for _, observed, menu in batch:
                    history = PrivateHistory(white)
                    for view in observed:
                        history.observe(view.decode())
                    inputs.append(history.encode([chess.Move.from_uci(m) for m in menu]))
                tokens = torch.from_numpy(np.stack([r[0] for r in inputs]))
                context = torch.from_numpy(np.stack([r[1] for r in inputs]))
                widest = max(len(r[2]) for r in inputs)
                actions = np.zeros((len(inputs),widest,4),dtype=np.int64)
                mask = torch.zeros((len(inputs),widest),dtype=torch.bool)
                for i,(_,_,moves) in enumerate(inputs):
                    actions[i,:len(moves)] = moves
                    mask[i,:len(moves)] = True
                logits,risk,_ = self.net(tokens,context,torch.from_numpy(actions))
                probs = self.net.played(logits,risk,mask).softmax(1).tolist()
                for key, p in zip(batch,probs,strict=True):
                    menu=key[2]
                    cache[key]=dict(zip(menu,p[:len(menu)],strict=True))
            self.pending.clear()
        return super().response(white,views,rows,cache)
