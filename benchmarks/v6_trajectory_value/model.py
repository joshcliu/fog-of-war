"""Train matched Monte Carlo and temporal-difference critics for a V6 search world."""
from collections import Counter
import numpy as np

PIECES = "pnbrqk"
VALUES = (1, 3, 3, 5, 9)

def transition(geometry, board, previous, current):
    white, black = current
    old_white, old_black = previous
    geometry_row = geometry.features(board)
    def seen(view, prior, enemy):
        gained = sum(o == "?" and n != "?" for o, n in zip(prior, view))
        lost = sum(o != "?" and n == "?" for o, n in zip(prior, view))
        visible = [view.count(p) for p in enemy]
        delta = [n - prior.count(p) for p,n in zip(enemy, visible)]
        return np.array([gained/8, lost/8, (64-view.count("?"))/32,
                         *visible, *delta], dtype=float)
    fog = seen(white, old_white, PIECES) - seen(black, old_black, PIECES.upper())
    material = sum(value*(board.pieces_mask(kind, True).bit_count()
                          -board.pieces_mask(kind, False).bit_count())
                   for kind,value in enumerate(VALUES,1))
    return np.r_[geometry_row, fog, material/6]

def represent(raw, scale, projection):
    x = raw / scale
    return np.concatenate([x, np.tanh(x @ projection)], axis=1)

def returns(estimates, outcome, lam):
    result = np.empty_like(estimates)
    result[-1] = outcome
    for i in range(len(result)-2, -1, -1):
        result[i] = (1-lam)*estimates[i+1] + lam*result[i+1]
    return result

def contract():
    probe = np.array([.2, -.5, .7])
    assert np.allclose(returns(probe, -1., 0.), [-.5,.7,-1.])
    assert np.allclose(returns(probe, -1., 1.), [-1,-1,-1])
    assert np.allclose(returns(probe, -1., .8), [-.628,-.66,-1])
    assert np.allclose(returns(np.ones(8), 1., .8), 1.)

def fit(games):
    counts = Counter(g["opening"] for g in games)
    raw = np.concatenate([g["x"] for g in games])
    weights = np.concatenate([np.full(len(g["x"]), 1/(len(counts)*counts[g["opening"]]*len(g["x"])))
                              for g in games])
    assert np.isclose(weights.sum(),1.)
    scale = np.maximum(.10, np.sqrt(weights @ (raw**2)))
    projection = np.random.default_rng(2349017).normal(size=(len(scale),64)) / np.sqrt(len(scale))
    x = represent(raw, scale, projection)
    assert np.allclose(represent(-raw[:16], scale, projection), -x[:16])
    xtw = x.T * weights
    normal = xtw @ x + .005 * np.eye(x.shape[1])
    lengths = [len(g["x"]) for g in games]
    boundaries = np.cumsum([0,*lengths])
    outcomes = np.repeat([g["result"] for g in games], lengths)
    direct = np.linalg.solve(normal, xtw @ outcomes)
    mapping = np.linalg.solve(normal,xtw)
    temporal = np.zeros_like(direct)
    for _ in range(16):
        estimates = np.clip(x @ temporal,-1,1)
        target = np.concatenate([returns(estimates[left:right],g["result"],.8)
                                 for g,left,right in zip(games,boundaries[:-1],boundaries[1:])])
        temporal = mapping @ target
    assert np.isfinite(direct).all() and np.isfinite(temporal).all()
    return dict(scale=scale, projection=projection, direct=direct, temporal=temporal)

def predictions(raw, model):
    x = represent(raw,model["scale"],model["projection"])
    return dict(material=np.tanh(raw[:,-1]), direct=np.clip(x @ model["direct"],-1,1),
                temporal=np.clip(x @ model["temporal"],-1,1))

