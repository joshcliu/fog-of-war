"""Compare close native choices on a shared sample from the live private belief."""
from collections import Counter
import math
import random
import time


def challenger(row, config):
    guard = row.get("kingGuard") or {}
    if (row.get("source") != "search" or row.get("error") or not guard.get("completed")
            or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])):
        return None
    move = row["move"]
    values, counts, worlds = guard["values"], guard["counts"], guard["worlds"]
    seen, danger = counts.get(move, (0, 0))
    if (worlds < 1 or seen != worlds or not math.isfinite(values.get(move, math.nan))):
        return None
    options = [a for a, (n, risk) in counts.items() if a != move and n == worlds
               and risk <= danger and math.isfinite(values.get(a, math.nan))
               and values[a] >= values[move] - config["maximumNativeValueDeficit"]]
    return min(options, key=lambda a: (-values[a], counts[a][1], a), default=None)


def branch(board, first, policy, seed, ply, limit, deadline):
    from referee import fow_moves, observation, outcome, position_key
    seat = board.turn
    b = board.copy(stack=False)
    reps = Counter({position_key(b): 1})
    b.push_uci(first)
    rng = random.Random(seed)
    for step in range(1, limit + 1):
        if time.monotonic() >= deadline:
            return None
        reps[position_key(b)] += 1
        terminal = outcome(b, reps)
        if terminal:
            score = .5 if terminal[0] == "1/2-1/2" else float((terminal[0] == "1-0") == seat)
            return (score, score)
        if step == limit:
            break
        menu = sorted(m.uci() for m in fow_moves(b))
        probabilities = policy.probabilities(observation(b, b.turn), menu, b.turn, ply + step)
        threshold = rng.random()
        acc = 0.
        action = menu[-1]
        for key in menu:
            acc += probabilities[key]
            if acc > threshold:
                action = key
                break
        b.push_uci(action)
    return (0., 1.)


def compare(row, view, menu, side, seed, policy, config, deadline):
    from referee import FowBoard, fow_moves, observation
    original = row["move"]
    alt = challenger(row, config)
    note = dict(original=original, alternative=alt, pairs=[], incompatible=0, applied=False)
    if alt is None or alt not in menu or original not in menu:
        return original, note
    roots = sorted(set(row["roots"]))
    rng = random.Random(f"{seed}|{row['digest']}|{row['ply']}")
    gains = []
    for fen in rng.sample(roots, min(config["worlds"], len(roots))):
        if time.monotonic() >= deadline:
            break
        b = FowBoard(fen)
        if (b.turn != side or observation(b, side) != view
                or {m.uci() for m in fow_moves(b)} != menu):
            note["incompatible"] += 1
            continue
        pair_seed = rng.getrandbits(64)
        pair = []
        for action in (original, alt):
            value = branch(b, action, policy, pair_seed, row["ply"], config["maxSuffixPlies"], deadline)
            if value is None:
                break
            pair.append(value)
        if len(pair) != 2 or time.monotonic() >= deadline:
            break
        note["pairs"].append(pair)
        gains.append(pair[1][0] - pair[0][1])
    if len(gains) >= config["minPairs"] and sum(gains)/len(gains) >= config["minimumMeanLowerGain"]:
        return alt, note
    return original, note


def install(directory, seed):
    import json
    from benchmarks.misty_catastrophe_shortcircuit import policy as native
    from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
    cfg = json.loads((directory / "rollout-config.json").read_text())
    actor = RolloutOpponent(directory / "rollout-model.json")
    parent = native.Controller

    class Controller(parent):
        def play(self, observations, clock, increment, fixed_iterations=None):
            import fow_bounded
            start = time.monotonic()
            allowance = min(clock, fow_bounded.budget(clock, increment))
            active = (fixed_iterations is None and self.history.ply + len(observations) >= cfg["firstPly"]
                      and allowance >= cfg["minimumTurnBudgetSeconds"])
            self.rollout_reserve_seconds = min(cfg["maximumSeconds"], cfg["fraction"]*allowance) if active else 0.
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or not active:
                return move, row
            snapshot = self.enum.snapshot
            if (self.own != move or self.decision != (snapshot, move.uci()) or snapshot is None
                    or (snapshot.endpoint, snapshot.digest) != (row["endpoint"], row["digest"])):
                return move, row
            deadline = min(start + allowance - .018, time.monotonic() + self.rollout_reserve_seconds)
            legal = {m.uci(): m for m in self.history.legal_moves()}
            selected, note = compare(row, self.history.current, set(legal), self.side, seed, actor, cfg, deadline)
            if selected != move.uci() and time.monotonic() <= start + allowance - .008:
                move = self.own = legal[selected]
                self.decision = (snapshot, selected)
                row["move"] = selected
                note["applied"] = True
            row["rolloutChoice"] = note
            row["decisionSeconds"] = time.monotonic() - start
            return move, row

    native.Controller = Controller

