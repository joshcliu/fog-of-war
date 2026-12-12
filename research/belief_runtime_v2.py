"""Portable scorer with audited dot products and finite intermediate checks.

V1 remains frozen for its recorded qualification. The local NumPy matmul path
emitted false floating-point warnings on bounded inputs; dot agreed with an
independent float64 contraction without warnings. This version fails closed on
any nonfinite layer before committing history or returning placement scores.
"""
import time
import numpy as np
from .belief_runtime import PlacementScorer as Parent, InventoryMasks, check, private_features


class PlacementScorer(Parent):
    def linear(self, x, name, suffix=''):
        w = self.weights
        value = np.dot(x, w[name + '.weight' + suffix].T) + w[name + '.bias' + suffix]
        if not np.isfinite(value).all():
            raise FloatingPointError('Nonfinite layer: ' + name)
        return value

    def _gru(self, x, h, prefix, suffix=''):
        w = self.weights
        a = np.dot(x, w[prefix + '.weight_ih' + suffix].T) + w[prefix + '.bias_ih' + suffix]
        b = np.dot(h, w[prefix + '.weight_hh' + suffix].T) + w[prefix + '.bias_hh' + suffix]
        if not np.isfinite(a).all() or not np.isfinite(b).all():
            raise FloatingPointError('Nonfinite GRU projection')
        ar, az, an = np.split(a, 3, axis=-1)
        br, bz, bn = np.split(b, 3, axis=-1)
        reset = np.exp(-np.logaddexp(np.float32(0), -(ar + br)))
        retain = np.exp(-np.logaddexp(np.float32(0), -(az + bz)))
        result = (1 - retain) * np.tanh(an + reset * bn) + retain * h
        if not np.isfinite(result).all():
            raise FloatingPointError('Nonfinite GRU state')
        return result

    def observe(self, feature, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        feature = private_features(feature)
        visible = feature[12] > 0
        enemy = feature[6:12]
        observed = np.where(enemy.sum(0) > 0, enemy.argmax(0) + 1, 0)
        last = np.where(visible, observed, self.last)
        age = np.where(visible, 0, np.minimum(self.age + 1, 64)).astype(np.float32)
        extra = np.concatenate((np.eye(8, dtype=np.float32)[last].transpose(2, 0, 1), age[None] / 64))
        x = np.concatenate((feature, extra))
        w = self.weights
        for name in ('encoder.0', 'encoder.2'):
            check(deadline, clock)
            windows = np.lib.stride_tricks.sliding_window_view(np.pad(x, ((0, 0), (1, 1), (1, 1))), (3, 3), axis=(1, 2))
            patches = windows.transpose(1, 2, 0, 3, 4).reshape(64, -1)
            value = np.dot(patches, w[name + '.weight'].reshape(16, -1).T) + w[name + '.bias']
            if not np.isfinite(value).all():
                raise FloatingPointError('Nonfinite convolution')
            x = np.maximum(value, 0).T.reshape(16, 8, 8)
        summary = np.tanh(self.linear(x.reshape(1, -1), 'summary.1'))
        hidden = self._gru(summary, self.hidden, 'memory')
        check(deadline, clock)
        self.hidden, self.last, self.age = hidden, last, age
        self.spatial, self.features = x.reshape(16, 64).T.copy(), feature
        self.events += 1

    def score(self, tokens, facts, *, deadline=None, clock=time.monotonic):
        check(deadline, clock)
        if self.features is None or facts.ply != self.events - 1:
            raise ValueError('Private history and inventory endpoint disagree')
        masks = InventoryMasks(self.features, facts).masks(tokens, deadline=deadline, clock=clock)
        tokens = np.asarray(tokens)
        if not len(tokens):
            raise ValueError('Need at least one candidate placement')
        w = self.weights
        h = np.repeat(self.hidden, len(tokens), axis=0)
        previous = np.full(len(tokens), 7, dtype=np.int64)
        total = np.zeros(len(tokens), dtype=np.float64)
        for index in range(64):
            check(deadline, clock)
            fixed = np.concatenate((self.hidden[0], self.spatial[index], w['square.weight'][index]))
            joined = np.concatenate((np.broadcast_to(fixed, (len(tokens), 88)), w['token.weight'][previous]), axis=1)
            h = self._gru(joined, h, 'decoder', '_l0')
            raw = np.where(masks[:, index], self.linear(h, 'output'), -np.inf)
            logs = raw - np.logaddexp.reduce(raw, axis=1)[:, None]
            total += logs[np.arange(len(tokens)), tokens[:, index]]
            previous = tokens[:, index]
        check(deadline, clock)
        if not np.isfinite(total).all():
            raise FloatingPointError('Nonfinite placement score')
        return total
