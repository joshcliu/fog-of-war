"""Stateful private predictor. Referee moves, the true board and outcomes are never arguments."""
import ctypes as C
import math
import time
from collections import Counter

from benchmarks.contextual_search.kernel import Model


class KingHunt:
    def __init__(self, library, odds, head):
        self.model = Model.load(library, odds, head)
        self.step = self.model.lib.king_hunt_parent
        self.step.argtypes = ([C.c_char_p]*5 + [C.POINTER(C.c_double)]*2 +
                              [C.POINTER(C.c_char_p), C.c_int, C.POINTER(C.c_double)])
        self.step.restype = C.c_int
        self.log_odds = 0.

    def predict(self, roots, previous, own, intermediate, current, actions, native):
        assert len(actions) == len(native) <= 4
        start = time.perf_counter()
        stride = 1+2*len(actions)
        accum = (C.c_double*(3*stride))()
        encoded = (C.c_char_p*len(actions))(*(m.encode() for m in actions))
        arguments = [s.encode() for s in (previous, own, intermediate, current)]
        parents = paths = 0
        for fen, n in Counter(roots).items():
            assert n == 1, "native search roots must be distinct"
            found = self.step(fen.encode(), *arguments, self.model.logits, self.model.weights,
                              encoded, len(actions), accum)
            if found < 0:
                raise ValueError("Invalid private transition")
            parents += found > 0
            paths += found
        prior = 1/(1+math.exp(-self.log_odds))
        posterior = prior
        risks = [native.copy() for _ in range(5)]
        if parents >= 8:
            likelihood_ratio = accum[2*stride]/accum[stride]
            posterior = 1/(1+math.exp(-(self.log_odds+math.log(likelihood_ratio))))
            for i in range(len(actions)):
                for which, weights in enumerate(((1,0,0),(0,1,0),(0,.5,.5),(0,1-prior,prior)), 1):
                    legal = sum(w*accum[t*stride+1+i] for t,w in enumerate(weights))
                    lost = sum(w*accum[t*stride+1+len(actions)+i] for t,w in enumerate(weights))
                    if legal:
                        risks[which][i] = .5*(native[i]+lost/legal)
            self.log_odds = max(-math.log(9), min(math.log(9), .85*self.log_odds+math.log(likelihood_ratio)))
        else:
            self.log_odds *= .85
        return dict(parents=parents, paths=paths, prior=prior, posterior=posterior,
                    risks=risks, ms=(time.perf_counter()-start)*1000)


def choose(risks):
    best = min(range(len(risks)), key=risks.__getitem__)
    return best if risks[0]-risks[best] >= .05 else 0
