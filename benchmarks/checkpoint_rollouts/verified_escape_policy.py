"""Fit the next move on discovery worlds, then hold that plan fixed on unseen worlds."""
from collections import defaultdict
import random
import time

import chess
from referee import FowBoard, fow_moves, observation


def plan_moves(rows):
    groups = defaultdict(list)
    for key, scores in rows:
        if key is not None:
            groups[key].append(scores)
    actions = {}
    for key, members in groups.items():
        totals = list(map(sum, zip(*members, strict=True)))
        actions[key] = key[2][totals.index(max(totals))]
    return actions


def on_unseen(key):
    _, view, menu = key
    values = {"p":1, "n":3, "b":3, "r":5, "q":9, "k":100, "-":0}
    def priority(m):
        return values[view[chess.parse_square(m[2:4])].lower()] + (values[m[4]]-1 if len(m)==5 else 0)
    return max(menu, key=priority)


def apply_move(reply, plan):
    key, scores = reply
    if key is None:
        return scores
    move = plan[key] if key in plan else on_unseen(key)
    return scores[key[2].index(move)]


def verified(row, view, menu, side, seed, deadline, policy):
    alt = policy.alternative(row)
    if alt is None or alt not in menu or row["move"] not in menu:
        return None
    note = dict(original=row["move"], alternative=alt, pairedRoots=0, incompatible=0, survival=[],
                validationGains=[], verifiedRoots=0, recommended=False, applied=False)
    roots = sorted(set(row["roots"]))
    if len(roots)<16:
        return note
    rng = random.Random(f"{seed}/{row['digest']}/{row['ply']}/escape1")
    trained = rng.sample(roots, 8)
    held = rng.sample(sorted(set(roots)-set(trained)), 8)
    samples = [[], []]
    plans = []
    for i, fen in enumerate(trained+held):
        if time.monotonic() >= deadline:
            return note
        b = FowBoard(fen)
        if b.turn != side or observation(b, side) != view or {m.uci() for m in fow_moves(b)} != menu:
            note["incompatible"] += 1
            return note
        pair = [policy.responses(b, a, deadline) for a in (row["move"],alt)]
        if None in pair or time.monotonic() >= deadline:
            return note
        if i<8:
            for acc, values in zip(samples,pair):
                acc.extend(values)
            note["pairedRoots"] += 1
            if i==7:
                note["survival"] = [policy.group_score(x) for x in samples]
                if note["survival"][1] - note["survival"][0] < .125:
                    return note
                plans = [plan_moves(x) for x in samples]
        else:
            scores = [sum(apply_move(r, action_plan) for r in replies)/len(replies)
                      for replies, action_plan in zip(pair, plans)]
            note["validationGains"].append(scores[1]-scores[0])
            note["verifiedRoots"] += 1
    gains = note["validationGains"]
    note["recommended"] = sum(gains)>0 and sum(g>0 for g in gains)>=2
    return note


def install(seed):
    import escape_policy
    def compare(row, view, menu, side, game_seed, deadline):
        return verified(row, view, menu, side, game_seed, deadline, escape_policy)
    escape_policy.compare = compare
    escape_policy.install(seed)
