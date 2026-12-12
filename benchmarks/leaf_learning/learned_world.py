"""Evaluate children of a simulated CFR world with the frozen fog-game value model."""
import ctypes as ct
import json
from pathlib import Path

FEATURES = 44
MASKS = ct.c_uint64 * 12
FLOATS = ct.POINTER(ct.c_double)
INTS = ct.POINTER(ct.c_int)
_DIRECTORY = Path(__file__).resolve().parent
_model = None
measured = {"batches": 0, "scoredChildren": 0, "changedChildren": 0}


def masks(board):
    return MASKS(*(board.pieces_mask(kind, side) for side in (True, False) for kind in range(1, 7)))


def indices(moves):
    return (ct.c_int * len(moves))(*(m.from_square | (m.to_square << 6) | ((m.promotion or 0) << 12) for m in moves))


class WorldValue:
    def __init__(self, library, weights=None):
        self.lib = ct.CDLL(str(library))
        self.lib.position_features.argtypes = [MASKS, ct.c_int, FLOATS]
        self.lib.children_features.argtypes = [MASKS, ct.c_int, INTS, ct.c_int, FLOATS]
        self.lib.correct_values.argtypes = [MASKS, ct.c_int, INTS, ct.c_int, FLOATS, FLOATS]
        for f in (self.lib.position_features, self.lib.children_features, self.lib.correct_values):
            f.restype = None
        self.weights = None if weights is None else (ct.c_double * (FEATURES + 1))(*weights)

    def features(self, board):
        row = (ct.c_double * FEATURES)()
        self.lib.position_features(masks(board), board.turn, row)
        return list(row)

    def successors(self, board, moves):
        out = (ct.c_double * (FEATURES * len(moves)))()
        self.lib.children_features(masks(board), board.turn, indices(moves), len(moves), out)
        return [list(out[i:i+FEATURES]) for i in range(0, len(out), FEATURES)]

    def adjust(self, board, perspective, scores):
        if not scores:
            return scores
        moves = list(scores)
        sign = 1 if perspective else -1
        values = (ct.c_double * len(moves))(*(sign * scores[m] for m in moves))
        self.lib.correct_values(masks(board), board.turn, indices(moves), len(moves), values, self.weights)
        updated = {move: sign * values[i] for i, move in enumerate(moves)}
        measured["batches"] += 1
        measured["scoredChildren"] += len(moves)
        measured["changedChildren"] += sum(abs(updated[m] - scores[m]) > 1e-8 for m in moves)
        return updated


def adjust(board, perspective, scores):
    global _model
    if _model is None:
        weights = json.loads((_DIRECTORY / "world_value.json").read_text())["weights"]
        if len(weights) != FEATURES + 1:
            raise ValueError("Unexpected fog leaf value model shape")
        _model = WorldValue(_DIRECTORY / "world_value.so", weights)
    return _model.adjust(board, perspective, scores)
