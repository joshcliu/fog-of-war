"""Compare open-loop plans with plans conditional on the observation after a scouting move."""
import ctypes
import hashlib
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean


@dataclass
class Branch:
    view: str
    reply: str
    terminal: int | None
    values: dict


class Oracle:
    def __init__(self, path):
        self.library = ctypes.CDLL(str(path))
        self.run = self.library.scout_branch
        self.run.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint64,
                             ctypes.c_int, ctypes.c_char_p, ctypes.c_size_t)
        self.run.restype = ctypes.c_int
        self.buffer = ctypes.create_string_buffer(8192)

    def branch(self, fen, move, seed, capture):
        if self.run(fen.encode(), move.encode(), seed, capture, self.buffer, len(self.buffer)):
            raise ValueError("Invalid live root, move or output size")
        view, outcome, *moves = self.buffer.value.decode().splitlines()
        reply, value = outcome.split()
        assert len(view) == 64
        if int(value) != 99:
            assert not moves
            return Branch(view, reply, int(value), {})
        values = dict((name, int(score)) for name, score in (line.split() for line in moves))
        assert len(values) == len(moves) > 0
        return Branch(view, reply, None, values)


def reply_seeds(history, phase, repeats):
    for capture in (False, True):
        for repeat in range(repeats):
            key = f"scout-v1/{history}/{phase}/{int(capture)}/{repeat}"
            yield int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big"), capture


def fit(worlds):
    """Both plans choose from exactly the same common legal moves."""
    live = [b for branches in worlds for b in branches if b.terminal is None]
    common = set.intersection(*(set(b.values) for b in live)) if live else set()
    if not common:
        return None
    def rank(branches):
        return sorted(common, key=lambda m: (-sum(b.values[m] for b in branches), m))
    by_view = defaultdict(list)
    counts = defaultdict(int)
    for branches in worlds:
        seen = set()
        for b in branches:
            if b.terminal is None:
                by_view[b.view].append(b)
                seen.add(b.view)
        for view in seen:
            counts[view] += 1
    return {"blind": rank(live), "views": {view: rank(branches)[0] for view, branches in by_view.items()
                                           if counts[view] >= 2}}


def evaluate(plan, worlds):
    blind_scores, informed_scores = [], []
    changed = fallback = 0
    for world in worlds:
        for b in world:
            if b.terminal is not None:
                blind_scores.append(b.terminal)
                informed_scores.append(b.terminal)
                continue
            fallback += plan["blind"][0] not in b.values
            blind = next((m for m in plan["blind"] if m in b.values), None)
            if blind is None:
                blind = min(b.values)
            informed = plan["views"].get(b.view, blind)
            if informed not in b.values:
                informed = blind
            changed += informed != blind
            blind_scores.append(b.values[blind])
            informed_scores.append(b.values[informed])
    return dict(blind=mean(blind_scores), informed=mean(informed_scores),
                changes=changed, fallback=fallback, scenarios=len(blind_scores))


def compare(worlds_by_arm):
    fits = []
    folds = []
    for worlds in worlds_by_arm:
        full = fit(worlds)
        if full is None:
            return None
        fits.append(full)
        scores = []
        for test in (0, 1):
            training = worlds[1-test::2]
            validation = worlds[test::2]
            fitted = fit(training)
            if fitted is None:
                return None
            scores.append(evaluate(fitted, validation))
        folds.append({k: sum(s[k]*s["scenarios"] for s in scores)/sum(s["scenarios"] for s in scores)
                      for k in ("informed", "blind")})
    values = [row["informed"] - row["blind"] for row in folds]
    switch = values[1] - values[0] >= .5 and folds[1]["informed"] >= folds[0]["informed"]
    return dict(plans=fits, folds=folds, incremental=values, switch=switch)
