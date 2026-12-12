"""Exact small information sets for training a policy on private observation histories."""
from collections import Counter
from dataclasses import dataclass
import math

from referee import FowBoard, fow_moves, observation, outcome, position_key


@dataclass
class History:
    board: object
    repetitions: Counter
    moves: tuple
    opponent_views: tuple
    probability: float


def conditional_histories(side, views, own_moves, opponent_policy, max_successors):
    """Condition on all observations and own actions since the initial position.

    opponent_policy sees its own views and moves in each hypothesized history.
    The caller must specify a fixed opponent distribution or evaluate each model
    separately. A capacity error discards the entire calculation.
    """
    board = FowBoard()
    if not views or observation(board, side) != views[0]:
        raise ValueError("Inconsistent initial view")
    expected_plies = set(range(0 if side else 1, len(views) - 1, 2))
    if set(own_moves) != expected_plies:
        raise ValueError("Own moves do not cover the requested private prefix")
    if max_successors < 1:
        raise ValueError("Positive work budget required")
    paths = [History(board, Counter({position_key(board): 1}), (), (observation(board, not side),), 1.)]
    expanded = 0
    for ply, next_view in enumerate(views[1:]):
        next_paths = []
        for path in paths:
            menu = {move.uci(): move for move in fow_moves(path.board)}
            if path.board.turn == side:
                action = own_moves[ply]
                if action not in menu:
                    continue
                weights = {action: 1.}
            else:
                previous = {i: path.moves[i] for i in range(1 if side else 0, ply, 2)}
                weights = opponent_policy(not side, path.opponent_views, previous)
                if set(weights) != set(menu) or not math.isclose(sum(weights.values()), 1., abs_tol=1e-6):
                    raise ValueError("Opponent policy disagrees with its legal menu")
                if any(not math.isfinite(p) or p < 0 for p in weights.values()):
                    raise ValueError("Invalid opponent action probability")
            for action, probability in weights.items():
                if probability == 0:
                    continue
                expanded += 1
                if expanded > max_successors:
                    raise OverflowError("Exact private-history expansion exceeded the work budget")
                child = path.board.copy(stack=False)
                child.push(menu[action])
                if observation(child, side) != next_view:
                    continue
                counts = path.repetitions.copy()
                counts[position_key(child)] += 1
                if outcome(child, counts) is not None:
                    continue
                next_paths.append(History(child, counts, path.moves + (action,),
                                          path.opponent_views + (observation(child, not side),),
                                          path.probability * probability))
        if not next_paths:
            return [], expanded
        # Normalization at each observation keeps longer evidence sequences in floating-point range.
        mass = math.fsum(p.probability for p in next_paths)
        for path in next_paths:
            path.probability /= mass
        paths = next_paths
    return paths, expanded
