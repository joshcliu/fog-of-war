"""Reorder a native depth-two expansion only within its selected parent and scope."""
import hashlib
import math
import random

import chess
from referee import FowBoard, observation


def move_name(key):
    return chess.Move(key & 63, (key >> 6) & 63, promotion=(key >> 12) or None).uci()


class ReplyOrder:
    def __init__(self, engine, model, mode, ply, seed):
        self.engine = engine
        self.model = model
        self.mode = mode
        self.ply = ply
        self.seed = seed
        self.roots = {}
        self.path = {}
        self.children = {}
        self.pending = {}
        self.seeded = set()
        self.calls = {}
        self.prob = {}
        self.decisions = []
        self.trace = []
        self.ordinal = 0

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def add_root_from_fen(self, fen):
        node = self.engine.add_root_from_fen(fen)
        self.roots[node] = fen
        self.path[node] = (node, ())
        return node

    def expand_node(self, node, seat):
        result = self.engine.expand_node(node, seat)
        self.pending[node] = result
        return result

    def seed_expansion(self, node, values, seat):
        result = self.engine.seed_expansion(node, values, seat)
        rows = self.pending.pop(node)
        assert len(values) == len(rows) and all(math.isfinite(v) for v in values)
        self.ordinal += 1
        if node not in self.path:
            return result
        rid, path = self.path[node]
        self.seeded.add(node)
        if len(path) <= 2:
            self.trace.append([self.ordinal, rid, list(path), len(rows)])
        if len(path) <= 1:
            children = {}
            for f,t,p,cid,term,*rest in rows:
                move = chess.Move(f,t,promotion=p or None).uci()
                self.path[cid] = (rid,path+(move,))
                children[move] = (cid,term)
            self.children[node] = children
        return result

    def select_leaf(self, root, exploring):
        leaf = self.engine.select_leaf(root, exploring)
        info = self.path.get(leaf)
        if info is None or len(info[1]) != 2:
            return leaf
        rid,(own,reply) = info
        parent = self.children[rid][own][0]
        call = self.calls.get(parent,0)
        self.calls[parent] = call+1
        if self.mode=='native' or call%2:
            return leaf
        keep = self.engine.kluss_keep_snapshot()
        allowed = None if keep is None else set(keep)
        menu = sorted(self.children[parent])
        feasible = [m for m in menu if not self.children[parent][m][1]
                    and self.children[parent][m][0] not in self.seeded
                    and (allowed is None or self.children[parent][m][0] in allowed)]
        assert reply in feasible
        if len(feasible) < 2:
            return leaf
        if parent not in self.prob:
            board = FowBoard(self.engine.node_fen(parent))
            self.prob[parent] = self.model.probabilities(observation(board,board.turn),menu,board.turn,self.ply+1)
        probs = self.prob[parent]
        salt = f'{self.seed}/{rid}/{own}/{call}'.encode()
        rng = random.Random(int.from_bytes(hashlib.sha256(salt).digest()[:8],'big'))
        weights = [probs[m] if self.mode=='learned' else 1. for m in feasible]
        selected = rng.choices(feasible,weights=weights,k=1)[0]
        self.decisions.append([rid,own,reply,selected,len(feasible)])
        return self.children[parent][selected][0]
