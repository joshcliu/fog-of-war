"""Torch-free slider-risk scoring and the registered move rule."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from benchmarks.slider_rays.features import SYMBOLS
from benchmarks.private_danger.predict import proposals


def shortlist(row):
    moves = proposals(row)
    if not moves:
        return []
    values = row["kingGuard"]["values"]
    return [move for move in moves if values[move] >= values[moves[0]] - .10]


def select(moves, values, raw, probability):
    if raw[0] == 0:
        return 0
    eligible = [i for i in range(1, len(moves))
                if probability[i] <= probability[0] - .04 and raw[i] <= raw[0] + .05]
    return min(eligible, key=lambda i: (probability[i], -values[i], moves[i]), default=0)


class Predictor:
    def __init__(self, path, history):
        self.history = history
        with np.load(path, allow_pickle=False) as model:
            self.layers = [(model[f"layers.{i}.weight"].reshape(32,-1).T.copy(),
                            model[f"layers.{i}.bias"]) for i in range(4)]
            self.output = model["out.weight"].T.copy(), model["out.bias"]

    def __call__(self, packed, locations):
        n = len(packed)
        code = np.eye(len(SYMBOLS), dtype=np.float32)
        current = code[packed[:,0]].transpose(0,2,1)
        last = code[packed[:,1]].transpose(0,2,1) if self.history else np.zeros_like(current)
        recency = np.exp2(packed[:,2:3].astype(np.float32) / -8) if self.history else np.zeros((n,1,64), np.float32)
        loc = np.eye(64, dtype=np.float32)[locations]
        x = np.concatenate((current,last,recency,loc),axis=1).reshape(n,-1,8,8)
        for weights, bias in self.layers:
            fields = sliding_window_view(np.pad(x, ((0,0),(0,0),(1,1),(1,1))), (3,3), axis=(2,3))
            fields = fields.transpose(0,2,3,1,4,5).reshape(n*64,-1)
            hidden = np.maximum(fields @ weights + bias, 0)
            x = hidden.reshape(n,8,8,32).transpose(0,3,1,2)
        squares = x.reshape(n,32,64)
        king = squares[np.arange(n),:,locations[:,2]]
        summary = np.concatenate((king, squares.mean(axis=2)), axis=1)
        logits = summary @ self.output[0] + self.output[1]
        assert np.isfinite(logits).all()
        return 1 / (1 + np.exp(-np.clip(logits,-80,80)))


def choose(row, memory, predictor, coefficient):
    moves = shortlist(row)
    if len(moves) < 2:
        return row["move"]
    guard = row["kingGuard"]
    raw = np.array([guard["counts"][m][1]/guard["worlds"] for m in moves])
    if raw[0] == 0:
        return moves[0]
    x, loc = zip(*(memory.encode(m) for m in moves))
    learned = predictor(np.stack(x), np.stack(loc))[:,0]
    risk = raw + coefficient * (learned - raw)
    index = select(moves, [guard["values"][m] for m in moves], raw, risk)
    return moves[index]
