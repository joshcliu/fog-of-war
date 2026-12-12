"""CPU-only NumPy execution of the frozen Current network, with no Torch import."""
import json
from pathlib import Path
import numpy as np
from benchmarks.public_policy.learning_data import encode


class Prior:
    def __init__(self, path):
        document = json.loads(Path(path).read_text())
        assert document['arm'] == 'current' and document['schema'] == 1
        self.weights = {k: np.asarray(v, dtype=np.float32) for k,v in document['weights'].items()}
        assert all(np.isfinite(v).all() for v in self.weights.values())

    def __call__(self, feature):
        x, actions, desc = encode(feature); w = self.weights; x = x[:20]
        for name in ('encoder.0', 'encoder.2'):
            windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, ((0,0),(1,1),(1,1))), (3,3), axis=(1,2))
            patches = windows.transpose(1,2,0,3,4).reshape(64,-1)
            x = np.maximum(patches @ w[name+'.weight'].reshape(16,-1).T+w[name+'.bias'], 0).T.reshape(16,8,8)
        summary = np.tanh(x.reshape(-1) @ w['summary.1.weight'].T+w['summary.1.bias'])
        squares = x.reshape(16,64).T
        joined = np.concatenate((np.broadcast_to(summary, (len(actions),32)),
            squares[actions[:,0]], squares[actions[:,1]], w['promotion.weight'][actions[:,2]], desc), axis=1)
        hidden = np.maximum(joined @ w['actor.0.weight'].T+w['actor.0.bias'], 0)
        logits = (hidden @ w['actor.2.weight'].T+w['actor.2.bias']+desc @ w['linear.weight'].T).ravel()
        exp = np.exp(logits-logits.max()); probabilities = .9*exp/exp.sum()+.1/len(actions)
        assert np.isfinite(probabilities).all() and (probabilities>0).all()
        return dict(zip(feature['legal'], map(float, probabilities)))


def move_key(move):
    def square(s): return ord(s[0])-97+8*(int(s[1])-1)
    promo = 0 if len(move)==4 else {'n':2, 'b':3, 'r':4, 'q':5}[move[4]]
    return square(move[:2]) | (square(move[2:4])<<6) | (promo<<12)


class Exploration:
    """Wrap one solve. Receives only a precomputed private action distribution."""
    def __init__(self, engine, probabilities, side, mixture, trace):
        self.engine, self.side, self.mixture, self.trace = engine, side, mixture, trace
        self.probabilities = {move_key(m): p for m,p in probabilities.items()}

    def __getattr__(self, name): return getattr(self.engine, name)

    def select_leaf(self, root, exploring):
        keys, _ = self.engine.node_children(root)
        # An empty/terminal root delegates without needing a distribution.
        if not keys or self.mixture == 0 or exploring != self.side:
            return self.engine.select_leaf(root, exploring)
        assert set(keys) == set(self.probabilities), 'Private legal actions disagree with search root'
        leaf, used, action = self.engine.select_leaf_with_root_prior(
            root, exploring, keys, [self.probabilities[k] for k in keys], self.mixture)
        self.trace.append(dict(root=root, exploring=exploring, proposed=used, action=action, leaf=leaf))
        return leaf
