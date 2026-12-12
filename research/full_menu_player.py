"""Portable inference for complete legal menus and private continuation values."""
import json
from pathlib import Path

import numpy as np

ALPHABET = "?-PNBRQKpnbrqk"
TABLE = np.full(256, 255, dtype=np.uint8)
for index, char in enumerate(ALPHABET):
    TABLE[ord(char)] = index
SWAP = np.array([ALPHABET.index(c.swapcase()) for c in ALPHABET], dtype=np.uint8)
SQUARES = np.arange(64)
BIT_SQUARES = np.arange(64, dtype=np.uint64)
FEATURES = 64 * 14 * 2 + 2 + 8
ACTIONS = 2 * 6 * 64 + 6 * 14 + 5


def private_view(text, white):
    v = TABLE[np.frombuffer(text.encode("ascii"), dtype=np.uint8)]
    assert len(v) == 64 and v.max() < 14
    return v if white else SWAP[v[SQUARES ^ 56]]


def native_views(keys, white):
    """Decode Rust's visible-square and piece bitsets for only our own seat."""
    masks = np.asarray([[k[0], *k[1]] for k in keys], dtype=np.uint64)
    bits = ((masks[:, :, None] >> BIT_SQUARES) & 1).astype(np.uint8)
    # First column is visibility; a visible piece adds 1..12 to the token.
    views = (bits[:, 0] + (bits[:, 1:] * np.arange(1, 13, dtype=np.uint8)[None, :, None]).sum(1)).astype(np.uint8)
    return views if white else SWAP[views[:, SQUARES ^ 56]]


def state_features(views, memory, own_turn, ply):
    views = np.atleast_2d(views)
    memory = np.atleast_2d(memory)
    stale = np.where(views == 0, memory, 0)
    n = len(views)
    turn = np.broadcast_to(np.asarray(own_turn, dtype=int), (n,))
    phase = np.broadcast_to(np.minimum(np.asarray(ply) // 16, 7), (n,))
    return np.column_stack((SQUARES * 14 + views, 896 + SQUARES * 14 + stale, 1792 + turn, 1794 + phase))


def move_features(view, fr, to, promo):
    role = view[fr].astype(np.int64) - 2
    if np.any(role < 0) or np.any(role > 5):
        raise ValueError("A proposed action must move a visible friendly piece")
    return np.stack((role * 64 + fr, 384 + role * 64 + to, 768 + role * 14 + view[to],
                     852 + promo), axis=-1)


class Player:
    def __init__(self, path):
        data = json.loads(Path(path).read_text())
        self.w = {k: np.asarray(v, dtype=np.float32) for k, v in data.items()}

    def states(self, views, memory, own_turn, ply):
        keys = state_features(views, memory, own_turn, ply)
        return np.tanh(self.w["state"][keys].sum(1) / 8 + self.w["bias"])

    def policy(self, state, keys):
        return (self.w["moves"][keys].sum(axis=-2) @ state) / 4 + self.w["offset"][keys].sum(axis=-1)

    def values(self, states):
        # A logistic probability mapped into the native solver's signed scale.
        return np.tanh((states @ self.w["value"] + self.w["valueBias"]) / 2)
