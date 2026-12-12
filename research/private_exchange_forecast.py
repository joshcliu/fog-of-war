"""Forecast an eight-ply exchange from private candidate boards and a frozen private move policy."""
import ctypes as C
from collections import Counter
import hashlib
import json
import random
import time

from benchmarks.contextual_search.kernel import Model


class Line(C.Structure):
    _fields_ = [("score", C.c_double), ("length", C.c_int), ("terminal", C.c_int), ("played", C.c_uint32*8)]


class PrivateExchangeForecast:
    def __init__(self, library, lookup, head):
        self.model = Model.load(library, lookup, head)
        self.simulate = self.model.lib.exchange_lines
        doubles = C.POINTER(C.c_double)
        self.simulate.argtypes = [C.c_char_p, C.c_char_p, C.c_char_p, C.c_int, doubles, doubles,
                                  doubles, C.POINTER(Line)]
        self.simulate.restype = C.c_int

    @staticmethod
    def quantiles(history):
        identity = {k: history[k] for k in ("side", "observations", "ownMoves")}
        seed = hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).digest()
        rng = random.Random(seed)
        return [rng.random() for _ in range(32*7)]

    def choose(self, history, roots, actions):
        start = time.perf_counter()
        if len(actions) != 2 or actions[0] == actions[1]:
            raise ValueError("expected two distinct legal action proposals")
        view = history["observations"][-1].encode()
        uniforms = self.quantiles(history)
        values = (C.c_double*len(uniforms))(*uniforms)
        forecasts, examples = [], []
        expected_side = "w" if history["side"] == "white" else "b"
        def abstain(reason):
            return dict(action=actions[0], abstention=reason, simulations=0, seconds=time.perf_counter()-start)
        if not roots:
            return abstain("empty sample")
        for action in actions:
            total = ended = total_plies = nonterminal_score = count = 0
            example = None
            for fen, multiplicity in Counter(roots).items():
                if fen.split()[1] != expected_side:
                    return abstain("incompatible side")
                lines = (Line*32)()
                n = self.simulate(fen.encode(), view, action.encode(), 32, values, self.model.logits, self.model.weights, lines)
                if n != 32 or any(line.length == 0 for line in lines):
                    return abstain("incompatible root")
                for line in lines:
                    total += line.score*multiplicity
                    ended += line.terminal*multiplicity
                    nonterminal_score += (1-line.terminal)*line.score*multiplicity
                    total_plies += line.length*multiplicity
                    count += multiplicity
                if example is None:
                    line = lines[0]
                    example = dict(fen=fen, moves=list(line.played[:line.length]), score=line.score, terminal=bool(line.terminal))
            forecasts.append(dict(mean=total/count, terminalFraction=ended/count, survivingContribution=nonterminal_score/count,
                                  simulatedPlies=total_plies, weightedLines=count))
            examples.append(example)
        pick = int(forecasts[1]["mean"] > forecasts[0]["mean"])
        return dict(action=actions[pick], abstention=None, estimates=forecasts, examples=examples,
                    simulations=64*len(set(roots)), sampledWorlds=len(roots), uniqueWorlds=len(set(roots)),
                    seconds=time.perf_counter()-start)
