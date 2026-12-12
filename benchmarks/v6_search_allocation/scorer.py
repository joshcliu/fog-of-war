"""Fit shared ridge scores for the incremental point value of a search allocation."""
import math
from pathlib import Path

import numpy as np

FEATURES = (
    "legalMoves", "ownPreviousMoves", "clockSeconds", "remainingLoopSeconds", "policyEntropy",
    "logTotalVisits", "leaderMass", "challengerMass", "challengerValueGap", "targetIsLeader",
    "targetMass", "targetValueVsMean", "targetValueVsBest", "targetVisitShare", "logTargetVisits",
    "targetVisitVariance",
)
ARMS = ("leader", "challenger")


def vector(row):
    if set(row) != set(FEATURES):
        raise ValueError("Unexpected allocation features")
    values = np.array([row[k] for k in FEATURES], dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite allocation features")
    return values


def fit(origins, *, held_out_openings, regularization=1.):
    """Rows contain only registered training origins; one vote per opening family."""
    if regularization <= 0 or not math.isfinite(regularization):
        raise ValueError("Invalid ridge regularization")
    features, gains, openings = [], [], set()
    for origin in origins:
        opening = origin["opening"]
        if opening in openings or opening in held_out_openings:
            raise ValueError("Duplicated or held-out opening in fit")
        openings.add(opening)
        # The three columns at one index share a continuation stream and focal seat.
        repeats = origin["repeats"]
        if not repeats or len({r["stream"] for r in repeats}) != len(repeats):
            raise ValueError("Missing or duplicated continuation")
        for r in repeats:
            if any(r[a] not in (0., .5, 1.) for a in ("native", *ARMS)):
                raise ValueError("Invalid terminal points")
        for arm in ARMS:
            features.append(vector(origin["features"][arm]))
            gains.append(np.mean([r[arm]-r["native"] for r in repeats]))
    if len(openings) < 2:
        raise ValueError("At least two independent training openings required")
    x, y = np.stack(features), np.array(gains)
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale < 1e-8] = 1.
    standardized = (x-mean)/scale
    weights = np.linalg.solve(standardized.T@standardized + regularization*np.eye(len(FEATURES)),
                              standardized.T@(y-y.mean()))
    weights /= scale
    return float(y.mean()-mean@weights), weights


def export(path, model, *, margin):
    intercept, weights = model
    values = [margin, intercept, *weights]
    if len(weights) != len(FEATURES) or margin < 0 or not np.isfinite(values).all():
        raise ValueError("Invalid fitted model")
    with Path(path).open("x") as f:
        print("fogitos-allocation-ridge-v1", *(format(v, ".17g") for v in values), file=f)
