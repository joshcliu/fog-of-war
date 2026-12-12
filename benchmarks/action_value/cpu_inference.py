"""NumPy action-value inference; no Torch, referee, or game-state access.

This scores the two supplied private action candidates. It does not choose a
move, change a search policy, load arbitrary pickle objects, or authorize play.
"""
import json
from pathlib import Path

import numpy as np

from benchmarks.public_policy.learning_data import encode


def affine(values, weights, bias):
    # Direct contractions avoid platform BLAS thread configuration and floating
    # status warnings observed in the Mac matrix-multiplication qualification.
    return np.einsum('...i,oi->...o', values, weights, optimize=False) + bias


def shapes(arm):
    assert arm in ('calibration', 'representation')
    required = {'linear.weight': (1, 32), 'linear.bias': (1,)}
    if arm == 'representation':
        required.update({
            'teacher.encoder.0.weight': (16, 20, 3, 3),
            'teacher.encoder.0.bias': (16,),
            'teacher.encoder.2.weight': (16, 16, 3, 3),
            'teacher.encoder.2.bias': (16,),
            'teacher.summary.1.weight': (32, 1024),
            'teacher.summary.1.bias': (32,),
            'teacher.promotion.weight': (5, 4),
            'residual.0.weight': (32, 100),
            'residual.0.bias': (32,),
            'residual.2.weight': (1, 32),
            'residual.2.bias': (1,),
        })
    return required


def convert(arm, state, checkpoint_sha256):
    """Convert only forward-used weights from an already verified checkpoint."""
    required = shapes(arm)
    document = dict(schema=1, arm=arm, checkpointSha256=checkpoint_sha256,
                    weights={k: np.asarray(state[k], dtype=np.float32).tolist()
                             for k in required})
    Scorer(document)  # Reject nonfinite/misshapen values before serialization.
    return document


class Scorer:
    def __init__(self, document):
        assert set(document) == {'schema', 'arm', 'checkpointSha256', 'weights'}
        assert document['schema'] == 1
        digest = document['checkpointSha256']
        assert isinstance(digest, str) and len(digest) == 64
        assert set(digest) <= set('0123456789abcdef')
        self.arm = document['arm']
        required = shapes(self.arm)
        assert set(document['weights']) == set(required)
        self.weights = {}
        for key, shape in required.items():
            value = np.asarray(document['weights'][key], dtype=np.float32)
            assert value.shape == shape and np.isfinite(value).all(), key
            value.setflags(write=False)
            self.weights[key] = value

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text()))

    def __call__(self, feature):
        assert set(feature) == {'private', 'actions', 'search'}
        moves = feature['actions']
        assert len(moves) == 2 and len(set(moves)) == 2
        x, actions, descriptors = encode(feature['private'])
        indices = [feature['private']['legal'].index(move) for move in moves]
        actions = actions[indices]
        search = np.asarray(feature['search'], dtype=np.float32)
        assert search.shape == (2, 12) and np.isfinite(search).all()
        numeric = np.concatenate((descriptors[indices], search), axis=1)
        assert np.isfinite(x).all() and np.isfinite(numeric).all()
        w = self.weights
        logits = affine(numeric, w['linear.weight'], w['linear.bias'])
        if self.arm == 'representation':
            x = x[:20]
            for name in ('teacher.encoder.0', 'teacher.encoder.2'):
                windows = np.lib.stride_tricks.sliding_window_view(
                    np.pad(x, ((0, 0), (1, 1), (1, 1))), (3, 3), axis=(1, 2))
                patches = windows.transpose(1, 2, 0, 3, 4).reshape(64, -1)
                x = np.maximum(affine(patches, w[name + '.weight'].reshape(16, -1),
                                      w[name + '.bias']), 0).T.reshape(16, 8, 8)
            summary = np.tanh(affine(x.reshape(-1), w['teacher.summary.1.weight'],
                                    w['teacher.summary.1.bias']))
            squares = x.reshape(16, 64).T
            joined = np.concatenate((
                np.broadcast_to(summary, (2, 32)), squares[actions[:, 0]],
                squares[actions[:, 1]], w['teacher.promotion.weight'][actions[:, 2]],
                numeric), axis=1)
            hidden = np.maximum(affine(joined, w['residual.0.weight'], w['residual.0.bias']), 0)
            logits = logits + affine(hidden, w['residual.2.weight'], w['residual.2.bias'])
        logits = logits.ravel()
        assert logits.shape == (2,) and np.isfinite(logits).all()
        # Stable sigmoid for either sign, without clipping or overflow.
        decay = np.exp(-np.abs(logits))
        result = np.where(logits >= 0, 1 / (1 + decay), decay / (1 + decay))
        assert np.isfinite(result).all() and ((0 <= result) & (result <= 1)).all()
        return result
