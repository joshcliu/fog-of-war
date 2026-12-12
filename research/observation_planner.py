"""Three-ply planning across hidden boards with a shared decision for each private history."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math

from referee import FowBoard, fow_moves, observation, outcome, position_key


@dataclass
class Reply:
    terminal: float | None
    observations: tuple
    values: dict
    prior_move: str | None


def legal(board):
    return tuple(sorted(m.uci() for m in fow_moves(board)))


def best(values):
    return min(values, key=lambda move: (-values[move], move))


def terminal(board, side, repetitions):
    result = outcome(board, repetitions)
    if result is None:
        return None
    return 0. if result[0] == "1/2-1/2" else (1. if (result[0] == "1-0") == side else -1.)


def sample(probabilities, quantile):
    total = math.fsum(probabilities.values())
    if not 0 <= quantile < 1 or not math.isclose(total, 1., abs_tol=1e-5):
        raise ValueError("Invalid policy distribution or sampling quantile")
    threshold = total * quantile
    cumulative = 0.
    for move in sorted(probabilities):
        cumulative += probabilities[move]
        if cumulative > threshold:
            return move
    return max(probabilities)


class Simulator:
    def __init__(self, policy, evaluator, ply):
        self.policy = policy
        self.evaluator = evaluator
        self.ply = ply
        self.priors = {}
        self.leaves = {}

    def probabilities(self, view, menu, side, ply):
        key = view, menu, side, ply
        if key not in self.priors:
            values = self.policy.probabilities(view, menu, side, ply)
            if set(values) != set(menu) or any(x < 0 or not math.isfinite(x) for x in values.values()):
                raise ValueError("Policy must assign finite probabilities to the private legal menu")
            self.priors[key] = values
        return self.priors[key]

    def followups(self, board, menu, side, reps):
        fen = board.fen(en_passant="fen", promoted=True)
        if fen not in self.leaves:
            moves = [board.parse_uci(action) for action in menu]
            children = []
            for move in moves:
                child = board.copy(stack=False)
                child.push(move)
                children.append(child)
            scores = self.evaluator.children(board, moves, children)
            self.leaves[fen] = {action: (score if side else -score) for action,score in zip(menu,scores,strict=True)}
        values = self.leaves[fen].copy()
        if any(n >= 2 for n in reps.values()):
            for action in menu:
                child = board.copy(stack=False)
                child.push_uci(action)
                key = position_key(child)
                if reps[key] >= 2:
                    counts = reps.copy()
                    counts[key] += 1
                    values[action] = terminal(child, side, counts)
        return values

    def observe_reply(self, board, first, quantile, root_repetitions=None):
        side = board.turn
        b = board.copy(stack=False)
        reps = Counter({position_key(b):1}) if root_repetitions is None else root_repetitions.copy()
        b.push_uci(first)
        reps[position_key(b)] += 1
        val = terminal(b,side,reps)
        if val is not None:
            return Reply(val, (), {}, None)
        after_own = observation(b,side)
        enemy_view = observation(b,not side)
        response = sample(self.probabilities(enemy_view,legal(b),not side,self.ply+1),quantile)
        b.push_uci(response)
        reps[position_key(b)] += 1
        val = terminal(b,side,reps)
        if val is not None:
            return Reply(val, (), {}, None)
        now, menu = observation(b,side), legal(b)
        prior = self.probabilities(now,menu,side,self.ply+2)
        return Reply(None,(after_own,now),self.followups(b,menu,side,reps),best(prior))


def fit(samples):
    """Each sample supplies all root moves; only new private observations select later actions."""
    if not samples:
        raise ValueError("An empty set has no identifiable plan")
    root_moves = set(samples[0])
    if not root_moves or any(set(row) != root_moves for row in samples):
        raise ValueError("Private root menus disagree")
    choices, root_values = {}, {}
    for first in sorted(root_moves):
        by_view = defaultdict(list)
        terminal_sum = 0.
        for row in samples:
            reply = row[first]
            if reply.terminal is None:
                by_view[reply.observations].append(reply.values)
            else:
                terminal_sum += reply.terminal
        choices[first] = {}
        value = terminal_sum
        for view, members in by_view.items():
            menu = set(members[0])
            if any(set(m) != menu for m in members):
                raise ValueError("Indistinguishable histories have different legal replies")
            summed = {a:math.fsum(m[a] for m in members) for a in sorted(menu)}
            action = best(summed)
            choices[first][view] = action
            value += summed[action]
        root_values[first] = value / len(samples)
    return best(root_values), choices, root_values


def evaluate(first, choices, replies):
    """Evaluate a frozen move and continuation map on independent boards and responses."""
    scores = []
    observed = new = 0
    for reply in replies:
        if reply.terminal is not None:
            scores.append(reply.terminal)
            continue
        action = choices.get(reply.observations)
        if action is None:
            action = reply.prior_move
            new += 1
        else:
            observed += 1
        scores.append(reply.values[action])
    return dict(value=math.fsum(scores)/len(scores), known=observed, new=new, samples=len(scores))


def compatible_boards(fens, view, side, menu):
    boards = []
    excluded = Counter()
    for fen in sorted(set(fens)):
        b = FowBoard(fen)
        if b.turn != side or observation(b,side) != view or legal(b) != menu:
            excluded["incompatible"] += 1
        elif terminal(b,side,Counter({position_key(b):1})) is not None:
            excluded["terminal"] += 1
        else:
            boards.append(b)
    return boards, dict(excluded)
