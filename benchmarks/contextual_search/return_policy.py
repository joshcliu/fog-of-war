"""Learn action values for an observation and its posterior over live boards."""
import ctypes as C
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
from pathlib import Path
import random

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/local-contingent-return-policy-2026-11-16-v1"


class Features(C.Structure):
    _fields_ = [("move", C.c_char * 6), ("values", C.c_double * 15)]


@lru_cache(maxsize=1)
def native():
    library = C.CDLL(str(OUT / "features.so"))
    compute = library.action_world_features
    compute.argtypes = [C.c_char_p, C.c_char_p, C.c_char_p, C.POINTER(Features), C.c_int]
    compute.restype = C.c_int
    return compute, (Features * 512)()


def rng_for(*fields):
    digest = hashlib.sha256("|".join(map(str, fields)).encode()).digest()
    return random.Random(int.from_bytes(digest, "big"))


def empirical(fens):
    counts = Counter(fens)
    total = sum(counts.values())
    return {fen: n / total for fen, n in counts.items()}


def compress(worlds, rng, limit=32):
    if len(worlds) <= limit:
        return worlds
    entries = sorted(worlds.items())
    cdf = np.cumsum([weight for _, weight in entries])
    indices = np.searchsorted(cdf, (rng.random() + np.arange(limit)) / limit)
    return empirical(entries[i][0] for i in indices)


def visible_features(view, move, white):
    def square(text):
        return ord(text[0]) - ord("a") + 8 * (int(text[1]) - 1)
    canon = view if white else view.swapcase()
    frm, to = square(move[:2]), square(move[2:4])
    mover = canon[frm]
    if mover not in "PNBRQK":
        raise ValueError("move origin absent in private observation")
    return [
        *[canon.count(p) for p in "PNBRQKpnbrqk?"],
        *[int(mover == p) for p in "PNBRQK"],
        *[int(canon[to] == p) for p in "pnbrqk?-"],
        frm % 8, to % 8, (frm ^ (0 if white else 56)) // 8,
        (to ^ (0 if white else 56)) // 8, int(len(move) == 5),
    ]


def describe(worlds, view, white, only=""):
    compute, buf = native()
    sums, squares = {}, {}
    masses = Counter()
    live = 0.
    for fen, weight in worlds.items():
        if (fen.split()[1] == "w") != white:
            raise ValueError("world has wrong side to move")
        n = compute(fen.encode(), view.encode(), only.encode(), buf, len(buf))
        if n < 0:
            raise ValueError("feature kernel rejected a board")
        if n == 0:
            continue
        live += weight
        for i in range(n):
            item = buf[i]
            action = item.move.decode()
            x = np.frombuffer(item.values, dtype=np.float64)
            if action not in sums:
                sums[action] = np.zeros(15)
                squares[action] = np.zeros(15)
            sums[action] += weight*x
            squares[action] += weight*(x*x)
            masses[action] += weight
    rows = {}
    for action, mass in masses.items():
        if abs(mass-live) > 1e-8:
            continue
        mean = sums[action]/mass
        sd = np.maximum(squares[action]/mass - mean**2, 0.) ** .5
        rows[action] = np.r_[visible_features(view,action,white), mean, sd]
    return rows, live


def decide(case_id, actions, prior, view, white, forest, kernel):
    from benchmarks.contextual_search.contingent import transition
    model, raw, buf = kernel[:3]
    root, _ = describe(prior, view, white)
    if not set(actions).issubset(root):
        raise ValueError("registered alternative missing")
    direct = forest.predict(np.stack([root[a] for a in actions]))
    details, xrows, cells = {}, [], []
    for action in actions:
        branches = transition(prior, action, model, raw, buf)
        details[action] = dict(terminal=branches.terminal, excluded=branches.excluded_prior,
                               groups=len(branches.children), examples=[], value=branches.terminal.get(1,0.)
                               + .5*branches.terminal.get(3,0.))
        allocated = 0.
        for history, weight, posterior in branches.allocate(8,rng_for(case_id,action)):
            sampled = compress(posterior,rng_for(case_id,action,*history))
            features, live = describe(sampled, history[1], white)
            if not features or abs(live-1)>1e-7:
                raise ValueError("missing common legal follow-up")
            # First posterior mean follows the public feature block. Index 3 is king exposure.
            min_risk = min(x[-27] for x in features.values())
            safe = sorted(m for m,x in features.items() if x[-27] <= min_risk+1e-9)
            start = len(xrows)
            xrows.extend(features[m] for m in safe)
            cells.append((action, history, weight, safe, start))
            allocated += weight
        if abs(allocated+sum(branches.terminal.values())-1)>1e-7:
            raise ValueError("lost terminal or observation mass")
    predictions = forest.predict(np.stack(xrows)) if xrows else []
    for action, history, weight, safe, start in cells:
        i = int(np.argmax(predictions[start:start+len(safe)]))
        value = float(predictions[start+i])
        details[action]["value"] += weight*value
        details[action]["examples"].append(dict(view=history[1],weight=weight,move=safe[i],value=value))
    return dict(direct=actions[int(np.argmax(direct))],
                contingent=max(actions,key=lambda a:details[a]["value"]),
                rootValues=dict(zip(actions,map(float,direct))), branches=details)
