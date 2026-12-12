"""Solve a two-ply signaling game over privately sampled Fog of War positions."""
from collections import Counter, defaultdict
from hashlib import sha256

import chess
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from referee import observation, outcome, position_key
from research.observation_planner import legal


def best_response_value(policy, fixed, groups):
    """Each reply column is a legal common response to one private signal."""
    return float(policy @ fixed + sum((policy @ table).min() for table in groups))


def solve(fixed, groups):
    """Maximize the first player's payoff against one best response per signal.

    A table contains only the probability-weighted contributions of actions
    generating this signal. Other actions contribute zero to this table.
    The disclosed pure scores let the defender respond separately to each move.
    """
    actions = len(fixed)
    pure = fixed.copy()
    for table in groups:
        pure += table.min(axis=1)
    top = next(i for i, v in enumerate(pure) if pure.max() - v <= 1e-12)
    baseline = np.eye(actions)[top]
    # If every signal has a reply minimizing every contributing row, even the
    # perfect information defender obtains its optimum with a shared response.
    conflict = sum(not np.any(np.all(table <= table.min(axis=1)[:, None] + 1e-12, axis=0)) for table in groups)
    if not conflict:
        return baseline, pure, float(pure[top]), conflict
    obj = -np.concatenate((fixed, np.ones(len(groups))))
    rows, cols, values = [], [], []
    constraint = 0
    for group, table in enumerate(groups):
        for reply in table.T:
            nonzero = np.flatnonzero(reply)
            rows.extend([constraint] * len(nonzero))
            cols.extend(nonzero)
            values.extend(-reply[nonzero])
            rows.append(constraint)
            cols.append(actions + group)
            values.append(1.)
            constraint += 1
    inequalities = coo_matrix((values, (rows, cols)), shape=(constraint, len(obj))).tocsr()
    result = linprog(obj, A_ub=inequalities, b_ub=np.zeros(constraint),
                     A_eq=[np.r_[np.ones(actions), np.zeros(len(groups))]], b_eq=[1.],
                     bounds=[(0., 1.)] * actions + [(None, None)] * len(groups), method="highs")
    if not result.success:
        raise RuntimeError(result.message)
    policy = np.maximum(0., result.x[:actions])
    policy /= policy.sum()
    value = best_response_value(policy, fixed, groups)
    if abs(value + result.fun) > 1e-6 or value + 1e-7 < pure[top]:
        raise ValueError("Inconsistent primal and independently recomputed best response")
    if value <= pure[top] + 1e-7:
        policy, value = baseline, float(pure[top])
    return policy, pure, value, conflict


def check_solver():
    # When the opponent cannot see the move, randomizing secures one half.
    zero = np.zeros(2)
    cross = np.array([[1., 0.], [0., 1.]])
    p, pure, value, _ = solve(zero, [cross])
    np.testing.assert_allclose(p, [.5, .5])
    np.testing.assert_allclose(pure, zero)
    assert abs(value - .5) < 1e-8
    separate = [cross * np.array([[1.], [0.]]), cross * np.array([[0.], [1.]])]
    np.testing.assert_allclose(solve(zero, separate)[0], [1., 0.])
    weighted = np.diag([1., 1./3.])
    np.testing.assert_allclose(solve(zero, [weighted])[0], [.25, .75])
    np.testing.assert_allclose(solve(np.array([.4, -.3]), [np.zeros((2, 1))])[0], [1., 0.])


def terminal_points(result, white):
    if result[0] == "1/2-1/2":
        return 0.
    return 1. if (result[0] == "1-0") == white else -1.


def choose(boards, actions, case_id, engine):
    actions = list(dict.fromkeys(actions))
    if not boards:
        return dict(policy={a:float(i == 0) for i, a in enumerate(actions)}, announced=actions[0],
                    gain=0., worlds=0, ambiguous=0, conflicting=0, replies=0)
    # Hash order avoids favoring specific piece locations in FEN sort order.
    def rank(board):
        fen = board.fen(en_passant="fen", promoted=True)
        return sha256(f"fow-private-move-disclosure-v1/{case_id}/{fen}".encode()).digest()
    selected = sorted(boards, key=rank)[:32]
    fixed = np.zeros(len(actions))
    groups = []
    ambiguous = replies = 0
    for board in selected:
        side = board.turn
        assert set(actions) <= set(legal(board))
        # Give the defender this starting world, including all earlier private
        # distinctions. Only its uncertainty about our coming move is modeled.
        signals = defaultdict(dict)
        for i, action in enumerate(actions):
            after = board.copy(stack=False)
            after.push_uci(action)
            counts = Counter([position_key(board), position_key(after)])
            terminal = outcome(after, counts)
            if terminal is not None:
                fixed[i] += terminal_points(terminal, side) / len(selected)
                continue
            menu = legal(after)
            signal = observation(after, not side), menu
            moves = [chess.Move.from_uci(m) for m in menu]
            ends = []
            for move in moves:
                end = after.copy(stack=False)
                end.push(move)
                ends.append(end)
            scores = engine.children(after, moves, ends)
            utilities = []
            for end, white_value in zip(ends, scores, strict=True):
                repetitions = counts.copy()
                repetitions[position_key(end)] += 1
                result = outcome(end, repetitions)
                utilities.append(terminal_points(result, side) if result else (white_value if side else -white_value))
            signals[signal][i] = utilities
            replies += len(moves)
        for (_, menu), entries in signals.items():
            table = np.zeros((len(actions), len(menu)))
            for i, row in entries.items():
                table[i] = np.array(row) / len(selected)
            groups.append(table)
            ambiguous += int(len(entries) > 1)
    policy, pure, value, conflict = solve(fixed, groups)
    revealed = next(a for a, v in zip(actions, pure) if max(pure) - v <= 1e-12)
    return dict(policy=dict(zip(actions, policy.tolist())), announced=revealed, announcedValues=dict(zip(actions,pure.tolist())),
                gain=float(value-max(pure)), worlds=len(selected), ambiguous=ambiguous, conflicting=int(conflict), replies=replies)
