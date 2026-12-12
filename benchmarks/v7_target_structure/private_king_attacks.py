"""Find threats using only the attacker's past views, actual own moves and native move."""
import hashlib
import json
from pathlib import Path
import sys

import chess

from benchmarks.private_danger.king_filter import KingFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from uniform_random import ObservationTracker, candidates


class AttackReader:
    def __init__(self, white, rates):
        self.side = white
        self.king = KingFilter(white, rates)
        self.sight = ObservationTracker(white)
        self.last_seen = None

    def observe(self, view):
        self.sight.observe(view)
        self.king.accept(view)
        square = view.find(self.king.enemy)
        if square >= 0:
            self.last_seen = (self.king.ply, chess.square_name(square))

    def rank(self, native):
        view = self.sight.current
        board, moves = candidates(view, self.side, self.sight.rights, self.sight.previous)
        unknown = sum(chess.BB_SQUARES[i] for i, symbol in enumerate(view) if symbol == '?')
        scores = {}
        for move in moves:
            board.push(move)
            occupied = unknown | board.occupied
            # Unknown intervening squares block every sliding attack. Thus even
            # the estimated pressure on a possible king square needs a clear ray.
            scores[move.uci()] = sum(p for sq, p in self.king.mass.items()
                                      if board.attackers_mask(self.side, sq, occupied))
            board.pop()
        assert native in scores
        def tie(move):
            return hashlib.sha256((view + move).encode()).digest()
        ordered = sorted(scores, key=lambda m: (-scores[m], m != native, tie(m)))
        best = ordered[0]
        return dict(native=native, pick=best if scores[best] - scores[native] >= .25 else native,
                    ranked=ordered, scores=scores, kingMass=self.king.mass.copy(), lastSeen=self.last_seen)


def load_rates(path):
    return json.loads(path.read_bytes())['rates']
