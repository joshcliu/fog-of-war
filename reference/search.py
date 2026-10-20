"""Paper-based PCFR+, growing trees and order-2 subgame reconstruction.

Values in the tree are from the searching player's perspective. Histories are
interned observation/action sequences, not current-board abstractions. Equations
and implementation qualifications are mapped in docs/obscuro-fidelity.md.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import math
import random
import threading
import time

from referee import fow_moves, observation
from reference.belief import key
from reference.evaluator import terminal


class SearchDeadline(TimeoutError):
    pass


def repetition_key(board):
    # Same equivalence relation as the MIT referee; no expensive FEN encoding.
    ep = board.ep_square if any(board.generate_pseudo_legal_ep()) else None
    return (board.pawns, board.knights, board.bishops, board.rooks, board.queens,
            board.kings, board.occupied_co[True], board.turn,
            board.clean_castling_rights(), ep)


def repeated(board):
    if len(board.move_stack) < 4:
        return False
    target, count = repetition_key(board), 1
    previous = board.copy(stack=True)
    for _ in range(min(board.halfmove_clock, len(board.move_stack))):
        previous.pop()
        if repetition_key(previous) == target:
            count += 1
            if count == 3:
                return True
    return False


def normalize(values):
    total = sum(values)
    return [v / total for v in values] if total > 0 else [1 / len(values)] * len(values)


def draw(probabilities, rng):
    target = rng.random() * sum(probabilities)
    for i, p in enumerate(probabilities):
        target -= p
        if target < 0:
            return i
    return len(probabilities) - 1


class Recall:
    """Collision-free persistent sequences shared by the live and searched game."""
    def __init__(self):
        self.links = {}
        self.lock = threading.RLock()

    def append(self, parent, event):
        with self.lock:
            pair = parent, event
            if pair not in self.links:
                self.links[pair] = len(self.links) + 1
            return self.links[pair]


class PRM:
    def __init__(self, n, seed=None):
        self.q = [0.] * n
        self.pred = [0.] * n
        self.strategy = [1. / n] * n
        if seed is not None:
            self.strategy = [float(i == seed) for i in range(n)]
        self.updates = 0

    def observe(self, utilities):
        value = sum(p * u for p, u in zip(self.strategy, utilities))
        regret = [u - value for u in utilities]
        self.q = [max(0., q + r) for q, r in zip(self.q, regret)]
        self.pred = regret
        self.strategy = normalize([max(0., q + r) for q, r in zip(self.q, self.pred)])
        self.updates += 1


@dataclass(eq=False)
class Info:
    identity: tuple
    player: bool
    actions: list
    rm: PRM = field(init=False)
    utilities: list = field(init=False)
    cf_values: list = field(init=False)
    visits: int = 0

    def __post_init__(self):
        n = len(self.actions)
        self.rm = PRM(n)
        self.utilities = [0.] * n
        self.cf_values = [0.] * n
        self.count = [2] * n
        self.mean = [0.] * n
        self.m2 = [2.] * n
        self.selected = [0] * n

    def exploration(self, strategy=None):
        support = [float(p > 0) for p in (self.rm.strategy if strategy is None else strategy)]
        support = normalize(support)
        q = [u + (m2 / n) * math.sqrt(self.visits) / (1 + a)
             for u, m2, n, a in zip(self.utilities, self.m2, self.count, self.selected)]
        best = max(range(len(q)), key=q.__getitem__)
        return [.5 * p + .5 * (i == best) for i, p in enumerate(support)]

    def visit(self, action):
        self.visits += 1
        self.selected[action] += 1
        # Observe every action's conditional value whenever the infoset is
        # visited; only the action-selection count depends on the sampled move.
        for a, utility in enumerate(self.utilities):
            self.count[a] += 1
            delta = utility - self.mean[a]
            self.mean[a] += delta / self.count[a]
            self.m2[a] += delta * (utility - self.mean[a])


@dataclass(eq=False)
class Node:
    board: object
    histories: tuple  # index 0=black, index 1=white, matching Python bool
    value: float = 0.
    terminal: bool = False
    info: Info | None = None
    children: list | None = None
    fresh: bool = True
    expanding: bool = False


@dataclass
class Root:
    node: Node
    counter_reach: float = 1.
    opponent_reach: float = 1.
    gift: float = 0.
    alternate: float | None = None
    fresh: bool = False


@dataclass
class Group:
    roots: list
    chance: list
    alt: float
    prior: float = 0.
    enter: PRM = field(default_factory=lambda: PRM(2))
    reach: float = 0.
    value: float = 0.


def value(node):
    if node.children is None:
        return node.value
    return sum(p * value(c) for p, c in zip(node.info.rm.strategy, node.children) if p > 0)


def cfr_pass(roots, player, me, update=True):
    """One player's full counterfactual pass; prune only opponent zero reach."""
    accum = {}
    sign = 1. if player == me else -1.

    def descend(node, reach):
        node.fresh = False
        children = node.children
        if children is None:
            return node.value
        info = node.info
        strategy = info.rm.strategy
        if info.player == player:
            action_values = [descend(child, reach) for child in children]
            totals, mass = accum.setdefault(info, ([0.] * len(children), [0.]))
            mass[0] += reach
            for a, u in enumerate(action_values):
                totals[a] += sign * reach * u
            return sum(p * u for p, u in zip(strategy, action_values))
        return sum(p * descend(child, reach * p)
                   for p, child in zip(strategy, children) if p > 0)

    for node, reach in roots:
        if reach > 0:
            descend(node, reach)
    for info, (utilities, mass) in accum.items():
        info.cf_values = utilities
        info.utilities = [u / mass[0] for u in utilities] if mass[0] else [0.] * len(utilities)
        if update:
            info.rm.observe(utilities)


def purify(strategy, stable, safe, rng):
    top = max(range(len(strategy)), key=strategy.__getitem__)
    if not safe:
        return top, [float(i == top) for i in range(len(strategy))]
    ranked = sorted(range(len(strategy)), key=strategy.__getitem__, reverse=True)
    kept = [top] + [i for i in ranked if i != top and stable[i] and strategy[i] > 0][:2]
    played = [p if i in kept else 0. for i, p in enumerate(strategy)]
    played[top] += 1. - sum(played)
    return draw(played, rng), played


class Search:
    def __init__(self, me, recall, evaluators, rng, min_worlds=256, rules=None):
        self.me, self.recall = me, recall
        self.evaluators, self.rng = evaluators, rng
        self.min_worlds = min_worlds
        self.roots = []
        self.infos = {}
        self.groups = []
        self.previous_value = math.inf
        self.generation = 0
        self.lock = threading.RLock()
        self.iterations = 0
        self.expansions = 0
        self.errors = []
        self.rules = rules
        self.hard_deadline = None

    def check_deadline(self):
        if self.hard_deadline is not None and time.perf_counter() >= self.hard_deadline:
            raise SearchDeadline('Search time allowance exhausted')

    def leaf(self, board, histories):
        result = terminal(board)
        if result is None and repeated(board):
            result = 0.
        return Node(board, histories, (result or 0.) * (1 if self.me else -1), result is not None)

    def expand(self, node, evaluator):
        self.check_deadline()
        with self.lock:
            if node.terminal or node.children is not None or node.expanding:
                return False
            node.expanding = True
        try:
            player = node.board.turn
            actions = sorted(fow_moves(node.board), key=lambda move: move.uci())
            views = self.rules.expand_views(node.board) if self.rules else None
            children = []
            for move in actions:
                board = node.board.copy(stack=True)
                board.push(move)
                histories = list(node.histories)
                histories[player] = self.recall.append(histories[player], 'a:' + move.uci())
                for side in (False, True):
                    view = views[move.uci()][side] if views else observation(board, side)
                    histories[side] = self.recall.append(histories[side], 'o:' + view)
                children.append(self.leaf(board, tuple(histories)))
            values = evaluator.children(node.board, actions, [c.board for c in children])
            for child, evaluated in zip(children, values):
                if not child.terminal:
                    child.value = evaluated * (1 if self.me else -1)
            identity = player, node.histories[player]
            with self.lock:
                info = self.infos.get(identity)
                if info is None:
                    info = Info(identity, player, actions)
                    sign = 1 if player == self.me else -1
                    best = max(range(len(children)), key=lambda i: sign * children[i].value)
                    info.rm = PRM(len(actions), best)
                    self.infos[identity] = info
                elif info.actions != actions:
                    raise RuntimeError('Perfect-recall infoset has inconsistent action sets')
                node.info = info
                node.value = max((1 if player == self.me else -1) * c.value for c in children) * (1 if player == self.me else -1)
                node.fresh = True
                node.children = children  # publish only after fully constructing the node
                self.expansions += 1
            return True
        finally:
            node.expanding = False

    def harvest(self, target_ply, actual_history):
        candidates = []
        # Refresh blueprint values under one fixed profile. The last CFR pass
        # computed its values before updating regrets, so they can be stale.
        cfr_pass([(r.node, p) for g in self.groups for r, p in zip(g.roots, g.chance)],
                 not self.me, self.me, update=False)
        margins = [sum(p * value(r.node) for r, p in zip(g.roots, g.chance)) - g.alt
                   for g in self.groups]
        root_value = sum(g.reach * margin for g, margin in zip(self.groups, margins))

        def walk(node, reach_me, reach_opp, gift):
            if node.board.ply() == target_ply:
                if not node.terminal:
                    candidates.append(Root(node, reach_me, reach_opp, gift, value(node) - gift))
                return
            if node.children is None or node.board.ply() > target_ply:
                return
            info = node.info
            baseline = sum(p * u for p, u in zip(info.rm.strategy, info.cf_values))
            for i, child in enumerate(node.children):
                p = info.rm.strategy[i]
                if info.player == self.me:
                    walk(child, reach_me * p, reach_opp, gift)
                else:
                    # Opponent utilities have the opposite sign to our values.
                    gain = max(0., baseline - info.cf_values[i])
                    walk(child, reach_me, reach_opp * p, gift + gain)

        for group, margin in zip(self.groups, margins):
            for root, chance in zip(group.roots, group.chance):
                # The old gadget root is also an opponent decision. Include
                # its gift; do not add gifts from an already-deleted game twice.
                walk(root.node, chance, group.reach, max(0., margin - root_value))
        # I² includes histories outside our actual I when the opponent cannot
        # distinguish them. Keep those nodes and re-optimize their strategies.
        opponent_keys = {r.node.histories[not self.me] for r in candidates
                         if r.node.histories[self.me] == actual_history}
        return [r for r in candidates if r.node.histories[not self.me] in opponent_keys]

    def construct(self, belief, history):
        self.generation += 1
        first = next(iter(belief.positions.values()))
        carried = self.harvest(first.ply(), history)
        in_actual = [r for r in carried if r.node.histories[self.me] == history]
        represented = {key(r.node.board) for r in in_actual}
        count = max(0, min(len(belief.positions), self.min_worlds) - len(in_actual))
        picked = belief.sample_unseen(count, self.rng, represented)
        roots = list(carried)
        for board in picked:
            histories = [0, 0]
            histories[self.me] = history
            histories[not self.me] = self.recall.append(0, f'fresh:{self.generation}:{key(board)}')
            roots.append(Root(self.leaf(board.copy(stack=False), tuple(histories)), fresh=True))
        if not roots:
            raise RuntimeError('Empty search root')
        self.roots = roots
        # Retain only reachable infosets, with their current regrets intact.
        self.infos = {}
        def register(node):
            if node.children is not None:
                self.infos[node.info.identity] = node.info
                for child in node.children:
                    register(child)
        for root in roots:
            register(root.node)
        # Evaluate every added root before solving: no silent under-sampling.
        for root in roots:
            self.expand(root.node, self.evaluators[0])
        self.actual = self.infos[(self.me, history)]
        grouped = {}
        for root in roots:
            grouped.setdefault(root.node.histories[not self.me], []).append(root)
        groups, y = [], []
        for members in grouped.values():
            chance = normalize([r.counter_reach for r in members])
            alt = sum(p * (r.alternate if r.alternate is not None else min(r.node.value, self.previous_value))
                      for r, p in zip(members, chance))
            groups.append(Group(members, chance, alt))
            y.append(max(r.opponent_reach for r in members))
        opponent_distribution = normalize(y)
        for group, p in zip(groups, opponent_distribution):
            group.prior = .5 * (p + 1 / len(groups))
        self.groups = groups
        self.selector = Info(('gadget', self.generation), not self.me, list(range(len(groups))))
        self.update_reaches()
        self.carried = len(carried)
        self.outside_actual = len(carried) - len(in_actual)
        self.fresh_roots = len(picked)

    def update_reaches(self):
        self.pmax = max(g.enter.strategy[0] for g in self.groups)
        for g, p in zip(self.groups, self.selector.rm.strategy):
            g.reach = self.pmax * g.prior * g.enter.strategy[0] + (1 - self.pmax) * p

    def iteration(self):
        self.check_deadline()
        cfr_pass([(r.node, g.reach * p) for g in self.groups for r, p in zip(g.roots, g.chance)], self.me, self.me)
        # The opponent's own gadget reach is excluded from its CF utilities.
        enters = [sum(p * value(r.node) for r, p in zip(g.roots, g.chance)) for g in self.groups]
        cfr_pass([(r.node, p) for g in self.groups for r, p in zip(g.roots, g.chance)], not self.me, self.me)
        utilities = []
        for group, entered in zip(self.groups, enters):
            group.value = entered
            group.enter.observe([-entered, -group.alt])
            utilities.append(group.alt - entered)
        self.selector.utilities = utilities
        self.selector.rm.observe(utilities)
        self.update_reaches()
        self.iterations += 1

    def expand_once(self, evaluator, rng):
        with self.lock:
            exploring = self.me if self.step % 2 == 0 else not self.me
            self.step += 1
            if exploring == self.me:
                distribution = normalize([g.reach for g in self.groups])
            else:
                # Apply the one-sided support/PUCT rule to the gadget root too.
                distribution = self.selector.exploration(normalize([g.reach for g in self.groups]))
            gi = draw(distribution, rng)
            self.selector.visit(gi)
            group = self.groups[gi]
            node = group.roots[draw(group.chance, rng)].node
            while node.children is not None:
                if node.fresh:
                    return
                info = node.info
                distribution = info.exploration() if info.player == exploring else info.rm.strategy
                action = draw(distribution, rng)
                info.visit(action)
                node = node.children[action]
            if node.terminal or node.expanding:
                return
        self.expand(node, evaluator)

    def solve(self, belief, history, seconds=1., rounds=None, parallel=True, hard_deadline=None):
        self.hard_deadline = hard_deadline
        start = time.perf_counter()
        before_iterations, before_expansions = self.iterations, self.expansions
        self.construct(belief, history)
        constructed = time.perf_counter()
        self.step = 0
        self.errors = []
        stop = threading.Event()
        deadline = min(constructed + seconds, hard_deadline) if hard_deadline is not None else constructed + seconds
        half = constructed + seconds / 2
        stable = None
        def record_support():
            nonlocal stable
            if (completed >= rounds / 2 if rounds is not None else time.perf_counter() >= half):
                current = [p > 0 for p in self.actual.rm.strategy]
                stable = current if stable is None else [a and b for a, b in zip(stable, current)]
        def worker(evaluator, seed):
            rng = random.Random(seed)
            try:
                while not stop.is_set() and time.perf_counter() < deadline:
                    self.expand_once(evaluator, rng)
            except SearchDeadline:
                stop.set()
            except BaseException as error:
                self.errors.append(error)
                stop.set()
        threads = []
        if parallel and rounds is None:
            for evaluator in self.evaluators:
                t = threading.Thread(target=worker, args=(evaluator, self.rng.getrandbits(64)))
                t.start()
                threads.append(t)
        completed = 0
        try:
            while completed == 0 or (completed < rounds if rounds is not None else time.perf_counter() < deadline):
                if self.errors:
                    raise self.errors[0]
                try:
                    self.iteration()
                except SearchDeadline:
                    break
                completed += 1
                record_support()
                if not threads:
                    self.expand_once(self.evaluators[0], self.rng)
                    self.expand_once(self.evaluators[-1], self.rng)
        finally:
            stop.set()
            for thread in threads:
                thread.join()
        if self.errors:
            raise self.errors[0]
        # Stop expanding first; refine the fixed tree for a further 10% budget.
        settle_end = time.perf_counter() + seconds * .1
        if hard_deadline is not None:
            settle_end = min(settle_end, hard_deadline)
        for i in range(10 if rounds is not None else 100000):
            if hard_deadline is not None and time.perf_counter() >= hard_deadline:
                break
            self.iteration()
            record_support()
            if rounds is None and time.perf_counter() >= settle_end:
                break
        if stable is None:
            stable = [False] * len(self.actual.actions)
        choice, played = purify(self.actual.rm.strategy, stable, self.pmax == 0., self.rng)
        actual_roots = [r for r in self.roots if r.node.histories[self.me] == history]
        weighted = [(r.node, g.reach * p) for g in self.groups for r, p in zip(g.roots, g.chance)
                    if r.node.histories[self.me] == history]
        weights = normalize([p for _, p in weighted])
        self.previous_value = sum(p * value(n) for (n, _), p in zip(weighted, weights))
        metrics = {'positions': len(belief.positions), 'rootWorlds': len(actual_roots),
                   'carriedWorlds': self.carried, 'offPathWorlds': self.outside_actual,
                   'freshWorlds': self.fresh_roots, 'infosets': len(self.infos),
                   'iterations': self.iterations - before_iterations,
                   'expansions': self.expansions - before_expansions,
                   'constructionSeconds': constructed - start,
                   'searchSeconds': time.perf_counter() - start, 'pmax': self.pmax,
                   'mixedActions': sum(p > 0 for p in played),
                   'strategy': {m.uci(): p for m, p in zip(self.actual.actions, played) if p > 0}}
        return self.actual.actions[choice], metrics
