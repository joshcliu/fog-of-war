"""Private king-location posterior with a conditional likelihood on represented squares."""
import math
from collections import Counter
import chess
import numpy as np
from benchmarks.private_danger.king_filter import KingFilter
from benchmarks.private_danger.predict import Sightings

FEATURES = ("log_count", "log_tracker", "home", "short_castle", "long_castle", "rank",
            "center", "recent_king_distance", "recent_same_king", "recent_seen",
            "own_king_distance", "early_home", "early_short", "early_long", "late_center",
            "recent_capture", "same_wing_as_last", "last_file_distance", "early_log_tracker",
            "late_log_count")


class Reader:
    def __init__(self, white, rates):
        self.white = white
        self.tracker = KingFilter(white, rates)
        self.seen = Sightings(white)
        self.last_king = (chess.E8 if white else chess.E1)
        self.last_ply = 0

    def accept(self, view):
        self.tracker.accept(view)
        self.seen.accept(view)
        visible = view.find("k" if self.white else "K")
        if visible >= 0:
            self.last_king, self.last_ply = visible, self.seen.ply

    def features(self, counts):
        squares = sorted(counts)
        n = sum(counts.values())
        raw = [counts[s]/n for s in squares]
        previous = self.tracker.mass
        home = chess.E8 if self.white else chess.E1
        ply = self.seen.ply
        own = self.seen.view.index("K" if self.white else "k")
        recent = math.exp(-(ply-self.last_ply)/12.)
        early = math.exp(-ply/30.)
        def vector(square, frequency):
            rank, file = divmod(square, 8)
            distance = chess.square_distance(square,self.last_king)
            rel = 7-rank if self.white else rank
            center = 1-(abs(rank-3.5)+abs(file-3.5))/7.
            lcount = math.log(frequency)
            lp = math.log(max(1e-6,previous.get(square,0.)))
            seen = self.seen.seen[square]
            capture = self.seen.captures[square]
            return [lcount,lp,square==home,square==home+2,square==home-2,rel/7.,center,
                    recent*distance/7.,recent*(not distance),math.exp(-(ply-seen)/8.) if seen>=0 else 0.,
                    chess.square_distance(own,square)/7.,early*(square==home),early*(square==home+2),
                    early*(square==home-2),(1-early)*center,
                    math.exp(-(ply-capture)/8.) if capture>=0 else 0.,
                    recent*((file>=4)==(self.last_king%8>=4)),recent*abs(file-self.last_king%8)/7.,
                    early*lp,(1-early)*lcount]
        return dict(squares=squares,raw=raw,tracker=dict(previous),
                    x=[vector(s,q) for s,q in zip(squares,raw,strict=True)])


def predict(row, model):
    x=np.asarray(row["x"],dtype=float)
    raw=np.asarray(row["raw"])
    logits = np.log(raw) + (x/np.asarray(model["scale"])) @ np.asarray(model["coefficients"])
    probabilities = np.exp(logits-logits.max())
    return .95*probabilities/probabilities.sum()+.05*raw


def controls(row):
    keys=row["squares"]
    raw=np.asarray(row["raw"])
    original={int(k):v for k,v in row["tracker"].items()}
    restricted=np.array([original.get(s,0.) for s in keys])
    restricted = restricted/restricted.sum() if restricted.sum() else raw.copy()
    blend=np.sqrt(raw*restricted)
    return dict(raw=dict(zip(keys,raw)),tracker=original,restricted=dict(zip(keys,restricted)),
                blend=dict(zip(keys,blend/blend.sum())))


def solve_weights(positions, row, model, white):
    """Mean-one per-world chance weights, preserving the relative weights within each king square."""
    squares=[b.king(not white) for b in positions]
    counts=Counter(squares)
    assert sorted(counts)==row["squares"] and np.allclose([counts[s]/len(squares) for s in sorted(counts)],row["raw"])
    distribution=dict(zip(row["squares"],predict(row,model),strict=True))
    return [len(squares)*distribution[s]/counts[s] for s in squares]
