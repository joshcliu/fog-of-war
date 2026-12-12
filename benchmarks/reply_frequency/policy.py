"""Update a small, complete belief using replies from the hypothetical mover's fog view."""
from collections import defaultdict
import math

import chess
from referee import FowBoard, fow_moves, observation, position_key


def context(white, ply, view):
    return f"{int(white)}:{ply}:{view}"


def forecast(evidence, menu):
    """Give each team one vote and two uniform pseudocounts within its vote."""
    if not evidence:
        return dict.fromkeys(menu, 1.0 / len(menu))
    probs = dict.fromkeys(menu, 0.0)
    for counts in evidence:
        denom = sum(counts.get(move, 0) for move in menu) + 2
        for move in menu:
            probs[move] += (counts.get(move, 0) + 2 / len(menu)) / (len(evidence) * denom)
    return probs


def full_roots(row):
    roots = row.get("roots") or []
    snapshot = row.get("snapshot") or {}
    return (snapshot.get("coverage") == "exact" and row["source"] == "search"
            and snapshot.get("endpoint") == row["ply"] and snapshot.get("digest") == row["digest"]
            and 0 < len(roots) == len(set(roots)) == snapshot["size"] <= 32)


def capturable(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def infer(table, previous, current, views):
    """The only live inputs are two private root sets, the own move, and three own views."""
    if current["ply"] != previous["ply"] + 2 or not full_roots(previous) or not full_roots(current):
        return None
    boards = [FowBoard(fen) for fen in current["roots"]]
    roots = {position_key(b): b for b in boards}
    if len(roots) != len(boards) or len(roots) < 2:
        return None
    side = boards[0].turn
    parents = []
    matches = 0
    for fen in previous["roots"]:
        board = FowBoard(fen)
        assert board.turn == side and observation(board, side) == views[0]
        move = chess.Move.from_uci(previous["move"])
        if move not in fow_moves(board):
            continue
        board.push(move)
        if capturable(board) or observation(board, side) != views[1]:
            continue
        key = context(not side, current["ply"] - 1, observation(board, not side))
        evidence = table.get(key)
        matches += bool(evidence)
        parents.append((board, evidence))
    if not matches:
        return None
    mass = defaultdict(float)
    for board, evidence in parents:
        menu = fow_moves(board)
        probabilities = forecast(evidence, [m.uci() for m in menu])
        for move in menu:
            board.push(move)
            key = position_key(board)
            if key in roots:
                mass[key] += probabilities[move.uci()]
            board.pop()
    if mass.keys() != roots.keys():
        return None
    assert all(b.turn == side and observation(b, side) == views[2] for b in boards)
    total = math.fsum(mass.values())
    weights = [.25 / len(boards) + .75 * mass[position_key(b)] / total for b in boards]
    assert abs(math.fsum(weights) - 1) < 1e-10
    return boards, weights


def choose(row, boards, weights):
    guard = row.get("kingGuard") or {}
    primary = row["move"]
    if not guard.get("completed") or (guard["endpoint"], guard["digest"]) != (row["ply"], row["digest"]):
        return None
    counts, values = guard["counts"], guard["values"]
    n = len(boards)
    if primary not in counts or counts[primary][0] != n or counts[primary][1] == 0:
        return None
    selected = [m for m, v in values.items() if math.isfinite(v)
                and v >= values[primary] - .35 and counts.get(m, [0])[0] == n]
    risk = {}
    for uci in selected:
        move = chess.Move.from_uci(uci)
        flags = []
        for b in boards:
            b.push(move)
            flags.append(capturable(b))
            b.pop()
        if sum(flags) != counts[uci][1]:
            return None
        risk[uci] = math.fsum(w for w, exposed in zip(weights, flags, strict=True) if exposed)
    if primary not in risk:
        return None
    best = min(risk, key=lambda m: (risk[m], -values[m], m))
    acted = risk[primary] - risk[best] >= .10
    return dict(primary=primary, alternative=best if acted else primary, risks=risk,
                uniform={m:counts[m][1] / n for m in selected})
