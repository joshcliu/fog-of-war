"""Predict extra game points from changing a native move in a private position."""
from collections import Counter

import numpy as np

# Both sides of a comparison use precisely the same sampled, compatible worlds.
FEATURES = ("stockfishMean", "stockfishStd", "stockfishMin", "kingExposed",
            "hiddenKingAttack", "pieceLostNext", "materialTaken", "enemyKingAttacked",
            "newSquares", "replyViewEntropy", "confirmedSightings", "refutedSightings")


def comparison(native, proposal):
    a = np.array([native[name] for name in FEATURES])
    b = np.array([proposal[name] for name in FEATURES])
    return np.concatenate((b - a, (a + b) / 2))


def kernel(x, y):
    distances = ((x[:, None, :] - y[None, :, :]) ** 2).mean(axis=2)
    return np.exp(-distances / 2)


def fit(examples, defenders):
    """Weight each opening family equally and compare the same moves across defenders."""
    inputs, targets, weights = [], [], []
    families = Counter(case["family"] for case in examples)
    for case in examples:
        native = case["native"]
        moves = sorted(set(case["features"]) - {native})
        for move in moves:
            inputs.append(comparison(case["features"][native], case["features"][move]))
            gains = [np.mean(case["returns"][side][move]) - np.mean(case["returns"][side][native])
                     for side in defenders]
            targets.append(np.mean(gains))
            weights.append(1 / (len(families) * families[case["family"]] * len(moves)))
    x = np.stack(inputs)
    w = np.array(weights)
    assert np.isclose(w.sum(), 1)
    location = w @ x
    scale = np.sqrt(w @ ((x - location) ** 2))
    scale[scale < 1e-7] = 1.
    z = np.clip((x - location) / scale, -4., 4.)
    average = float(w @ targets)
    # Weighted kernel ridge about the historical average advantage. The constant
    # penalty bounds the influence of a single unusual, high-scoring position.
    coefficients = np.linalg.solve(kernel(z, z) + np.diag(.02 / w), np.array(targets) - average)
    return dict(defenders=list(defenders), location=location.tolist(), scale=scale.tolist(),
                anchors=z.tolist(), coefficients=coefficients.tolist(), average=average)


def decide(model, features, native):
    moves = sorted(set(features) - {native})
    gains = {native: 0.}
    if moves:
        x = np.stack([comparison(features[native], features[move]) for move in moves])
        z = np.clip((x - model["location"]) / model["scale"], -4., 4.)
        estimates = model["average"] + kernel(z, np.asarray(model["anchors"])) @ model["coefficients"]
        if not np.isfinite(estimates).all():
            raise ValueError("Non-finite move preference")
        gains.update(zip(moves, map(float, estimates), strict=True))
    return min(gains, key=lambda a: (-gains[a], a != native, a)), gains
