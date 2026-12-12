"""Retrieve played moves using only the acting player's observed board history."""
from dataclasses import dataclass
import numpy as np

SYMBOLS = "?-PNBRQKpnbrqk"
CODE = {symbol: index for index, symbol in enumerate(SYMBOLS)}

def normalize_move(move, side):
    if side == "white":
        return move
    return move[0] + str(9 - int(move[1])) + move[2] + str(9 - int(move[3])) + move[4:]

def representation(view, memory, ages, side):
    if side == "black":
        view = "".join(view[i ^ 56].swapcase() for i in range(64))
        memory = "".join(memory[i ^ 56].swapcase() for i in range(64))
        ages = [ages[i ^ 56] for i in range(64)]
    v = np.fromiter((CODE[c] for c in view), np.uint8, count=64)
    m = np.fromiter((CODE[c] for c in memory), np.uint8, count=64)
    own = np.where((v >= 2) & (v < 8), v, 0)
    enemy = np.where(v >= 8, v, 0)
    recent = np.where((m >= 8) & (np.asarray(ages) <= 8), m, 0)
    return np.stack([own, enemy, v != 0, recent])

@dataclass
class Library:
    boards: np.ndarray
    plies: np.ndarray
    moves: np.ndarray
    families: np.ndarray

    def votes(self, feature, neighbors):
        legal = [normalize_move(m, feature["side"]) for m in feature["legal"]]
        # Mask before ranking so each neighbor supplies an action we can play.
        ids = np.flatnonzero(np.isin(self.moves, legal))
        menu = {m: i for i, m in enumerate(legal)}
        here = representation(feature["view"], feature["memory"], feature["ages"], feature["side"])
        phase = np.minimum(abs(self.plies[ids].astype(int) - feature["ply"]), 32)
        # Integer eighths give exact, reproducible distances and phase ties.
        delta = np.count_nonzero(self.boards[ids] != here, axis=2)
        distances = phase + 8 * (3 * delta[:, 0] + 3 * delta[:, 1] + delta[:, 2] + delta[:, 3])
        result = {}
        for name, metric in (("retrieval", distances), ("phase", phase)):
            counts = [0] * len(menu)
            seen = set()
            for i in ids[np.argsort(metric, kind="stable")]:
                family = int(self.families[i])
                if family in seen:
                    continue
                seen.add(family)
                counts[menu[self.moves[i]]] += 1
                if len(seen) == neighbors:
                    break
            result[name] = dict(zip(feature["legal"], counts, strict=True))
        return result
