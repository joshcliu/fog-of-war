"""One private, clock-bounded extra look at the two candidate moves during king danger."""
from collections import defaultdict
import math
import random
from time import monotonic

import chess
from referee import FowBoard, observation, fow_moves

PIECE_VALUES = (1, 3, 3, 5, 9)


def pair(row):
    guard = row.get("kingGuard") or {}
    if (row["source"] not in ("search", "search_checkpoint") or row.get("error")
            or not guard.get("completed") or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])
            or row["inputClockSeconds"] < 15 or row["ply"] < 16 or not 4 <= len(set(row["roots"])) <= 32):
        return None
    original = row["move"]
    n, risk = guard["counts"].get(original, (0, 0))
    values = {m:v for m,v in (guard.get("values") or {}).items() if v is not None and math.isfinite(v)}
    if not risk or n != guard["worlds"] or original not in values:
        return None
    best = max(values.values())
    options = [m for m,(seen,exposure) in guard["counts"].items() if seen == n and exposure < risk
               and m in values and values[m] >= best - .2]
    if options:
        return [original, min(options, key=lambda m: (guard["counts"][m][1], -values[m], m))]


def payoff(board, side):
    king = board.king(not board.turn)
    wins = 1. if board.turn == side else -1.
    if king is None or board.is_attacked_by(board.turn, king):
        return wins
    if board.halfmove_clock >= 100:
        return 0.
    if not any(board.generate_pseudo_legal_moves()):
        return -wins
    return None


def material(board, side):
    score = sum(value * (board.pieces_mask(piece, side).bit_count() - board.pieces_mask(piece, not side).bit_count())
                for piece, value in enumerate(PIECE_VALUES, start=1))
    return .65 * math.tanh(score / 8.)


def tree(root, action, deadline):
    side = root.turn
    board = root.copy(stack=False)
    board.push_uci(action)
    end = payoff(board, side)
    if end is not None:
        return (None, end)
    our_view = observation(board, side)
    replies = sorted(fow_moves(board), key=lambda m: m.uci())
    opp_key = observation(board, not side), tuple(m.uci() for m in replies)
    branches = []
    for reply in replies:
        if monotonic() >= deadline:
            return None
        board.push(reply)
        end = payoff(board, side)
        if end is not None:
            branches.append((None, end))
        else:
            menu = sorted(fow_moves(board), key=lambda m: m.uci())
            our_key = our_view, observation(board, side), tuple(m.uci() for m in menu)
            scores = []
            for move in menu:
                board.push(move)
                v = payoff(board, side)
                scores.append(material(board, side) if v is None else v)
                board.pop()
            branches.append((our_key, scores))
        board.pop()
    return opp_key, branches


def solve(trees):
    # Fit one executable continuation per private observation. Each root has equal weight,
    # and enemy choices within that root have a uniform prior during this first pass.
    follows = {}
    for key, branches in trees:
        if key is None:
            continue
        weight = 1 / len(branches)
        for own, scores in branches:
            if own is not None:
                sums = follows.setdefault(own, [0.] * len(scores))
                for j, v in enumerate(scores):
                    sums[j] += weight*v
    choices = {key:max(range(len(s)), key=s.__getitem__) for key,s in follows.items()}
    opponents = {}
    result = 0.
    for key, branches in trees:
        if key is None:
            result += branches
        else:
            sums = opponents.setdefault(key, [0.] * len(branches))
            for i,(own, scores) in enumerate(branches):
                sums[i] += scores if own is None else scores[choices[own]]
    return (result + sum(min(v) for v in opponents.values())) / len(trees)


def choose(row, view, menu, white, seed, seconds=2.):
    started = monotonic()
    deadline = started + seconds
    actions = pair(row)
    assert actions and set(actions) <= set(menu)
    roots = sorted(set(row["roots"]))
    random.Random(f"durable-defense-v1/{seed}/{row['digest']}").shuffle(roots)
    arms = [[], []]
    complete = 0
    values = None
    examined = 0
    for fen in roots:
        if monotonic() >= deadline - .08:
            break
        board = FowBoard(fen)
        assert board.turn == white and observation(board, white) == view
        assert {m.uci() for m in fow_moves(board)} == set(menu)
        trees = [tree(board, a, deadline - .08) for a in actions]
        if None in trees:
            break
        for arm, t in zip(arms, trees, strict=True):
            arm.append(t)
        scores = [solve(arm) for arm in arms]
        if monotonic() >= deadline:
            break
        complete += 1
        values = scores
        examined += sum(0 if key is None else len(branches) for key, branches in trees)
    switch = complete >= 4 and values[1] - values[0] >= .05
    return dict(action=int(switch), roots=complete, available=len(roots), values=values,
                seconds=monotonic()-started, enemyReplies=examined)
