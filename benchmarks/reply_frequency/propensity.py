"""Private legal action features and smoothed selection frequencies for hidden replies."""
import chess

PRIOR_COUNT = 8.


def attacks_home(view, white, kind, origin, target):
    """Could the moved piece attack the enemy's home square through the visible board?"""
    home = chess.E8 if white else chess.E1
    if view[home] not in ("?", "k" if white else "K"):
        return False
    if kind == "p":
        return bool(chess.BB_PAWN_ATTACKS[white][target] & chess.BB_SQUARES[home])
    if kind in ("k", "n"):
        attacks = chess.BB_KING_ATTACKS if kind == "k" else chess.BB_KNIGHT_ATTACKS
        return bool(attacks[target] & chess.BB_SQUARES[home])
    ray = chess.ray(target, home)
    diagonal = (target % 8 != home % 8 and target // 8 != home // 8)
    if not ray or target == home or (kind == "b" and not diagonal) or (kind == "r" and diagonal):
        return False
    return all(square == origin or view[square] in "-?" for square in chess.scan_forward(chess.between(target, home)))


class MoveFeatures:
    def __init__(self, white, ply, view):
        self.white = white
        self.phase = 0 if ply < 12 else 1 if ply < 26 else 2
        self.view = view

    def keys(self, move):
        src, dst = move.from_square, move.to_square
        kind = self.view[src].lower()
        captured = self.view[dst].lower()
        if kind == "p" and captured == "-" and src % 8 != dst % 8:
            captured = "p"
        basic = f"{self.phase}:{kind}:{captured}:{move.promotion or 0}"
        threat = int(attacks_home(self.view, self.white, kind, src, dst))
        middle = f"{basic}:{threat}"
        flip = 0 if self.white else 56
        return basic, middle, f"{middle}:{src^flip}:{dst^flip}"


class ReplyRates:
    def __init__(self, fit):
        self.fit = fit

    def get(self, key):
        white, ply, view = key.split(":", 2)
        return [ActionRates(self.fit, MoveFeatures(white == "1", int(ply), view))]


class ActionRates:
    def __init__(self, fit, features):
        self.fit = fit
        self.features = features
        self.cache = {}

    def get(self, uci, default):
        if uci not in self.cache:
            rate = 1.
            for key in self.features.keys(chess.Move.from_uci(uci)):
                observed, expected = self.fit.get(key, (0., 0.))
                rate = (observed + PRIOR_COUNT * rate) / (expected + PRIOR_COUNT)
            self.cache[uci] = rate
        return self.cache[uci]
