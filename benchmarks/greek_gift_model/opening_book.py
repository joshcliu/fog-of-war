"""Stochastic opening repertoire keyed by the complete private wire prefix."""
from hashlib import sha256
import random


class OpeningBook:
    def __init__(self, table, side, seed):
        self.table = table
        self.history = sha256(side.encode("ascii"))
        self.random = random.Random(seed)
        self.active = True
        self.turn = 0

    def observe(self, views):
        self.turn += 1
        for view in views:
            assert len(view) == 64
            self.history.update(b"v" + view.encode("ascii"))
        return self.history.hexdigest()

    def commit(self, move):
        self.history.update(b"m" + move.encode("ascii") + b"|")

    def lookup(self, views):
        key = self.observe(views)
        entry = self.table.get(key)
        if self.turn > 6 or not entry:
            self.active = False
        return entry if self.active else None

    def choose(self, views, native):
        entry = self.lookup(views)
        if entry:
            moves, counts = zip(*sorted(entry["moves"].items()))
            move = self.random.choices(moves, counts, k=1)[0]
        else:
            move = native
        self.commit(move)
        return move, entry
