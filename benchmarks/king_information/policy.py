"""Estimate which hidden king locations two moves distinguish in the player's own view."""
from collections import Counter, defaultdict
from math import isfinite, log2
from time import monotonic

import chess
from referee import FowBoard, fow_moves, observation, position_key


def entropy(counts):
    size = sum(counts.values())
    return sum((count / size) * log2(size / count) for count in counts.values())


def remaining_uncertainty(views, squares):
    groups = defaultdict(Counter)
    for view, square in zip(views, squares, strict=True):
        groups[view][square] += 1
    return sum(sum(counts.values()) * entropy(counts) for counts in groups.values()) / len(squares)


def native_pair(row):
    guard = row.get("kingGuard") or {}
    if (row["ply"] < 24 or row["source"] != "search" or row["error"]
            or not guard.get("completed") or row["endpoint"] != row["ply"]
            or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])):
        return None
    actual = row["move"]
    n = guard["worlds"]
    values = guard["values"]
    counts = guard["counts"]
    if not n or counts.get(actual) != [n, 0] or not isfinite(values.get(actual, float("nan"))):
        return None
    options = [move for move, value in values.items() if move != actual and isfinite(value)
               and counts.get(move) == [n, 0] and value >= values[actual] - .10]
    if not options:
        return None
    return actual, min(options, key=lambda move: (-values[move], move))


def compare(roots, current_view, legal, actions, deadline=None):
    """All worlds and both moves must finish or the caller keeps its native choice."""
    def expired():
        return deadline is not None and monotonic() >= deadline

    if not 4 <= len(roots) <= 32 or len(set(actions)) != 2 or not set(actions) <= legal:
        return None
    move_pair = [chess.Move.from_uci(name) for name in actions]
    squares = []
    after = [[], []]
    unique = set()
    for fen in roots:
        if expired():
            return None
        board = FowBoard(fen)
        side = board.turn
        key = position_key(board)
        if key in unique or observation(board, side) != current_view:
            return None
        unique.add(key)
        if {move.uci() for move in fow_moves(board)} != legal:
            return None
        king = board.king(not side)
        if king is None or board.is_attacked_by(side, king):
            return None
        squares.append(king)
        for index, move in enumerate(move_pair):
            board.push(move)
            after[index].append(observation(board, side))
            board.pop()
    if expired():
        return None
    initial = entropy(Counter(squares))
    residual = [remaining_uncertainty(views, squares) for views in after]
    if expired():
        return None
    return dict(rootCount=len(roots), kingSquares=len(set(squares)), beforeBits=initial,
                afterBits=residual, gainBits=residual[0] - residual[1],
                distinctViews=[len(set(views)) for views in after])


def should_switch(measurement):
    return measurement is not None and measurement["gainBits"] >= .25
