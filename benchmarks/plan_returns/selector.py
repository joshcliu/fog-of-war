"""A small contextual option selector fit to within-position differences in game points."""
import numpy as np


def fit(examples):
    # Each example carries one assigned option's outcome minus its matched native control.
    weights = []
    for option in range(8):
        sample = [e for e in examples if e["option"] == option]
        assert len(sample) >= 12
        x = np.asarray([e["features"] for e in sample], dtype=float)
        y = np.asarray([e["gain"] for e in sample], dtype=float)
        penalty = np.diag([12.] + [24.]*(x.shape[1]-1))
        weights.append(np.linalg.solve(x.T @ x + penalty, x.T @ y).tolist())
    return dict(weights=weights, nativeAdvantage=0.)


def choose(model, case):
    X = np.asarray(case["features"])
    gains = (X*np.asarray(model["weights"])).sum(axis=1)
    option = int(np.argmax(gains))
    return (option if gains[option] > 0. else -1), gains.tolist()


def features(history, encoder, experts):
    state = encoder.states(history.view, history.memory[:64], True, history.ply)[0]
    prior = experts.start(state)
    # Each feature is available before any recorded or counterfactual continuation.
    board = history.view
    return [[1., min(history.ply, 64)/32.-1., float((board != 0).mean())*2-1.,
             min(int((board >= 8).sum()), 8)/4.-1., float(np.tanh((p + np.log(8))/2))]
            for p in prior]
