"""Choose a search scheduler from information available before searching the turn."""
import numpy as np

VALUES = dict(P=1, N=3, B=3, R=5, Q=9, K=0)
FEATURES = ("phase", "visibility", "our_material", "visible_enemy_material",
            "best_capture", "capture_fraction", "king_moves", "observed_change")


def square(uci):
    return ord(uci[0]) - ord("a") + 8 * (int(uci[1]) - 1)


def features(side, observations, legal):
    view = observations[-1]
    ours = str.isupper if side == "white" else str.islower
    own = sum(VALUES[p.upper()] for p in view if p.isalpha() and ours(p))
    enemy = sum(VALUES[p.upper()] for p in view if p.isalpha() and not ours(p))
    targets = [view[square(m[2:4])] for m in legal]
    captures = [VALUES[p.upper()] for p in targets if p.isalpha() and not ours(p)]
    king = "K" if side == "white" else "k"
    return [min(1., (len(observations) - 1) / 100), (64 - view.count("?")) / 64,
            own / 39, enemy / 39, max(captures, default=0) / 9,
            len(captures) / len(legal), sum(view[square(m[:2])] == king for m in legal) / len(legal),
            sum(x != y for x, y in zip(observations[-2], view, strict=True)) / 64]


def fit(rows, gains):
    x = np.array(rows, dtype=float)
    y = np.array(gains, dtype=float)
    center = x.mean(axis=0)
    x = x - center
    weights = np.linalg.solve(x.T @ x + 2 * np.eye(x.shape[1]), x.T @ (y - y.mean()))
    return dict(features=list(FEATURES), weights=weights.tolist(), intercept=float(y.mean() - center @ weights))


def predict(model, row):
    return model["intercept"] + sum(w * x for w, x in zip(model["weights"], row, strict=True))
