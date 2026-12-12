"""Compare two root moves with a single executable next move per private history."""
from collections import Counter, defaultdict
import math
import random
import time

import chess
from referee import FowBoard, fow_moves, observation, outcome


def alternative(row):
    guard = row.get("kingGuard") or {}
    if (row.get("source") != "search" or row.get("error") or not guard.get("completed")
            or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"])):
        return None
    n, loss = guard["counts"].get(row["move"], (0, 0))
    if not loss or n != guard["worlds"]:
        return None
    choices = [m for m, (seen, risk) in guard["counts"].items()
               if seen == n and risk < loss and math.isfinite(guard["values"].get(m, math.nan))]
    return min(choices, key=lambda m: (guard["counts"][m][1], -guard["values"][m], m), default=None)


def opponent_replies(board):
    side = board.turn
    view = observation(board, side)
    menu = sorted(fow_moves(board), key=lambda m: m.uci())
    values = {"p": 1, "n": 3, "b": 3, "r": 5, "q": 9, "k": 100, "-": 0}
    target = "k" if side else "K"
    targets = [view.index(target)] if target in view else ([58, 60, 62] if side else [2, 4, 6])
    visible = chess.Board(None)
    visible.set_piece_map({s: chess.Piece.from_symbol(c) for s, c in enumerate(view) if c not in "-?"})
    def capture(m):
        return values[view[m.to_square].lower()] + (values[chess.piece_symbol(m.promotion)] - 1 if m.promotion else 0)
    def pressure(m):
        b = visible.copy(stack=False)
        piece = b.remove_piece_at(m.from_square)
        b.set_piece_at(m.to_square, chess.Piece(m.promotion or piece.piece_type, side))
        attacked = b.attacks_mask(m.to_square)
        return capture(m) * .32 + max(2 * bool(attacked & chess.BB_SQUARES[t])
            + .14 * (attacked & chess.BB_KING_ATTACKS[t]).bit_count()
            + .17 * (chess.square_distance(m.from_square,t)-chess.square_distance(m.to_square,t)) for t in targets)
    return [max(menu, key=capture), max(menu, key=pressure)]


def points(board, side):
    end = outcome(board, Counter())
    if end is None:
        return None
    return .5 if end[0] == "1/2-1/2" else float((end[0] == "1-0") == side)


def responses(board, first, deadline):
    side = board.turn
    b = board.copy(stack=False)
    b.push_uci(first)
    first_end = points(b, side)
    if first_end is not None:
        return [(None, first_end)] * 2
    observed = observation(b, side)
    result = []
    for reply in opponent_replies(b):
        b.push(reply)
        end = points(b, side)
        if end is not None:
            result.append((None, end))
        else:
            menu = sorted(fow_moves(b), key=lambda m: m.uci())
            key = (observed, observation(b, side), tuple(m.uci() for m in menu))
            scores = []
            for m in menu:
                if time.monotonic() >= deadline:
                    return None
                b.push(m)
                end = points(b, side)
                scores.append(1. if end is None else end)
                b.pop()
            result.append((key, scores))
        b.pop()
    return result


def group_score(rows):
    total = 0.
    groups = defaultdict(list)
    for key, values in rows:
        if key is None:
            total += values
        else:
            groups[key].append(values)
    for members in groups.values():
        total += max(map(sum, zip(*members, strict=True)))
    return total / len(rows)


def compare(row, view, menu, side, seed, deadline):
    move = row["move"]
    alt = alternative(row)
    if alt is None or move not in menu or alt not in menu:
        return None
    roots = sorted(set(row["roots"]))
    rng = random.Random(f"{seed}/{row['digest']}/{row['ply']}/escape1")
    arms = [[], []]
    note = dict(original=move, alternative=alt, pairedRoots=0, incompatible=0,
                survival=[], recommended=False, applied=False)
    for fen in rng.sample(roots, min(8, len(roots))):
        if time.monotonic() >= deadline:
            break
        b = FowBoard(fen)
        if b.turn != side or observation(b, side) != view or {m.uci() for m in fow_moves(b)} != menu:
            note["incompatible"] += 1
            continue
        pair = [responses(b, a, deadline) for a in (move, alt)]
        if None in pair or time.monotonic() >= deadline:
            break
        for acc, resp in zip(arms, pair):
            acc.extend(resp)
        note["pairedRoots"] += 1
    if note["pairedRoots"] >= 2:
        note["survival"] = [group_score(samples) for samples in arms]
        note["recommended"] = note["survival"][1] - note["survival"][0] >= .125
    return note


def install(seed):
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller
    class EscapeController(parent):
        def play(self, observations, clock, increment, fixed_iterations=None):
            start = time.monotonic()
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if move is None or fixed_iterations is not None or alternative(row) is None:
                return move, row
            snap = self.enum.snapshot
            if (snap is None or self.own != move or self.decision != (snap, move.uci())
                    or (snap.endpoint, snap.digest) != (row["endpoint"], row["digest"])):
                return move, row
            latest = start + min(clock, row["budgetSeconds"]) - .015
            deadline = min(latest - .004, time.monotonic() + .220)
            legal = {m.uci(): m for m in self.history.legal_moves()}
            note = compare(row, self.history.current, set(legal), self.side, seed, deadline)
            if note:
                row["kingEscape"] = note
                if note["recommended"] and time.monotonic() < latest:
                    guard = row["kingGuard"]
                    assert guard["output"] == move.uci()
                    code = note["alternative"]
                    guard.update(parentOutput=move.uci(), output=code, changed=code!=guard["input"],
                                 reason="greater paired two-turn king survival")
                    move = self.own = legal[code]
                    self.decision = (snap, code)
                    row["move"] = code
                    note["applied"] = True
            row["decisionSeconds"] = time.monotonic() - start
            return move, row
    policy.Controller = EscapeController
