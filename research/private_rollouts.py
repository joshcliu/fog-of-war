"""Experimental private-policy rollouts with resumable, balanced estimates.

The simulator owns physical states. A policy receives only PrivateInput. The
initial belief/weights and continuation policy are explicit model assumptions;
this module is neither an equilibrium solver nor a belief-recovery algorithm.
"""
from __future__ import annotations

from collections import Counter, OrderedDict
from dataclasses import dataclass, replace
import math
import random
import time

import chess
from research.history_particles import FowBoard, fow_moves, observation, outcome, position_key, fen
from research.history_particles_native import NativeRules
from uniform_random import candidates


@dataclass(frozen=True)
class PrivateInput:
    side: bool
    view: str
    previous: str | None
    rights: int
    last_own_move: str | None
    ply: int

    def legal(self):
        return tuple(sorted(m.uci() for m in candidates(
            self.view, self.side, self.rights, self.previous)[1]))

    def after(self, view, own_action=None):
        rights = self.rights
        if own_action:
            move = chess.Move.from_uci(own_action)
            if self.view[move.from_square].lower() == 'k':
                rights = 0
            rights &= ~chess.BB_SQUARES[move.from_square]
        rank = 0 if self.side else 7
        if view[chess.square(4, rank)] != ('K' if self.side else 'k'):
            rights = 0
        for file in (0, 7):
            square = chess.square(file, rank)
            if view[square] != ('R' if self.side else 'r'):
                rights &= ~chess.BB_SQUARES[square]
        return PrivateInput(self.side, view, self.view, rights,
                            own_action or self.last_own_move, self.ply + 1)


def analytic_policy(private):
    """Explicit diagnostic policy, not a trained or qualified playing policy.

    It mixes the two highest privately scored actions 3:1. Material captures,
    promotions and a preference for not immediately reversing our move define
    its entire information dependence. Lexical ties make it reproducible.
    """
    if type(private) is not PrivateInput:
        raise TypeError('Policy accepts only PrivateInput')
    values = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9, 'k': 100, '-': 0, '?': 0}
    def score(action):
        move = chess.Move.from_uci(action)
        capture = values[private.view[move.to_square].lower()]
        promotion = values.get(action[4:] or '-', 0)
        reverse = private.last_own_move is not None and action[:4] == (
            private.last_own_move[2:4] + private.last_own_move[:2])
        return 10 * capture + promotion - .1 * reverse
    ranked = sorted(private.legal(), key=lambda a: (-score(a), a))[:2]
    if not ranked:
        raise ValueError('Policy called on an actor with no legal action')
    return tuple(zip(ranked, (1.,) if len(ranked) == 1 else (.75, .25)))


@dataclass(frozen=True)
class Snapshot:
    fen: str
    views: tuple[str, str]  # black, white
    key: tuple
    turn: bool
    terminal: tuple | None


class Rules:
    """Bounded physical transition cache, never a cache of private policies."""
    def __init__(self, library=None, capacity=1024):
        self.native = NativeRules(library) if library else None
        self.capacity = capacity
        self.cache = OrderedDict()
        self.calls = self.hits = 0

    @staticmethod
    def python_snapshot(board):
        return Snapshot(fen(board), (observation(board, False), observation(board, True)),
                        position_key(board), board.turn, outcome(board, Counter()))

    @staticmethod
    def native_snapshot(facts):
        text = facts.fen.decode()
        terminal = outcome(FowBoard(text), Counter()) if facts.terminal else None
        return Snapshot(text, (facts.view(False), facts.view(True)), facts.key,
                        bool(facts.turn), terminal)

    def expand(self, text):
        self.calls += 1
        if text in self.cache:
            self.hits += 1
            self.cache.move_to_end(text)
            return self.cache[text]
        if self.native:
            facts, edges = self.native.expand(text)
            parent = self.native_snapshot(facts)
            children = {a: self.native_snapshot(e.child) for a, e in edges.items()}
        else:
            board = FowBoard(text)
            parent = self.python_snapshot(board)
            children = {}
            for move in sorted(fow_moves(board), key=lambda m: m.uci()):
                child = board.copy(stack=False)
                child.push(move)
                children[move.uci()] = self.python_snapshot(child)
        self.cache[text] = parent, children
        if len(self.cache) > self.capacity:
            self.cache.popitem(last=False)
        return parent, children


@dataclass(frozen=True)
class World:
    snapshot: Snapshot
    private: tuple[PrivateInput, PrivateInput]
    repetitions: tuple
    actions: tuple[str, ...] = ()

    @classmethod
    def fixture(cls, initial_fen, rules):
        """Synthetic declared starts only; not an arbitrary arena-board input."""
        snapshot, _ = rules.expand(initial_fen)
        rights = snapshot.key[2]
        contexts = tuple(PrivateInput(side, snapshot.views[int(side)], None,
                          rights & (chess.BB_RANK_1 if side else chess.BB_RANK_8),
                          None, 0) for side in (False, True))
        return cls(snapshot, contexts, (snapshot.key,))

    @classmethod
    def from_history(cls, query, history, rules):
        """Replay an already sampled history and verify its private endpoints."""
        state = cls.fixture(query.initial_fen, rules)
        white = [state.private[1].view]
        black = [state.private[0].view]
        for action in history.actions:
            state = state.step(action, rules)
            white.append(state.private[1].view)
            black.append(state.private[0].view)
        assert state.snapshot.fen == history.current_fen
        assert tuple(white) == history.white_views and tuple(black) == history.black_views
        assert state.repetitions == history.repetition_keys
        assert tuple(white if query.side else black) == query.observations
        return state

    def terminal(self):
        result = self.snapshot.terminal
        # Referee king-capture outcomes precede repetition draws.
        if result and result[1] == 'King capturable':
            return result
        if Counter(self.repetitions)[self.snapshot.key] >= 3:
            return '1/2-1/2', 'Threefold repetition'
        return result

    def step(self, action, rules):
        if self.terminal():
            raise ValueError('Cannot step a terminal state')
        _, children = rules.expand(self.snapshot.fen)
        actor = self.snapshot.turn
        legal = self.private[int(actor)].legal()
        if set(legal) != set(children):
            raise ValueError('Private move generation differs from physical rules')
        if action not in legal:
            raise ValueError('Illegal private rollout action')
        child = children[action]
        contexts = tuple(p.after(child.views[i], action if i == actor else None)
                         for i, p in enumerate(self.private))
        return World(child, contexts, self.repetitions + (child.key,), self.actions + (action,))


def terminal_value(world, root_side):
    terminal = world.terminal()
    if not terminal:
        return None
    result = terminal[0]
    white_value = 1. if result == '1-0' else -1. if result == '0-1' else 0.
    return white_value if root_side else -white_value


def root_actions(world, maximum=4):
    private = world.private[int(world.snapshot.turn)]
    selected = [a for a, _ in analytic_policy(private)]
    for action in private.legal():
        if action not in selected and len(selected) < maximum:
            selected.append(action)
    return tuple(selected)


def exact_values(worlds, weights, actions, horizon, rules, clairvoyant=False):
    """Exhaust fixed-policy continuations. Cutoff reward is exactly zero.

    Clairvoyant is a deliberately wrong control that picks the best physical
    action for the mover. Never used by sampled private rollouts.
    """
    root_side = worlds[0].snapshot.turn
    def continuation(world, remaining):
        value = terminal_value(world, root_side)
        if value is not None:
            return value
        if remaining == 0:
            return 0.
        policy = analytic_policy(world.private[int(world.snapshot.turn)])
        values = [(p, continuation(world.step(a, rules), remaining - 1)) for a, p in policy]
        if clairvoyant:
            return (max if world.snapshot.turn == root_side else min)(v for _, v in values)
        return math.fsum(p * v for p, v in values)
    return {a: math.fsum(w * continuation(s.step(a, rules), horizon - 1)
                         for s, w in zip(worlds, weights)) for a in actions}


def categorical(items, masses, point):
    cumulative = 0.
    for item, mass in zip(items, masses):
        cumulative += mass
        if point < cumulative:
            return item
    return items[-1]


class RolloutSearch:
    """Each committed round evaluates every action on a common sampled world.

    A deadline retains the current trajectory, action index and random tape.
    Estimates expose only whole balanced rounds; partial work resumes exactly.
    No actor receives the sampled physical state or the other player's memory.
    """
    def __init__(self, worlds, weights, actions, horizon, seed, rules):
        if not worlds or len(worlds) != len(weights) or not 1 <= horizon <= 32:
            raise ValueError('Invalid finite rollout problem')
        if any(not math.isfinite(w) or w <= 0 for w in weights) or abs(sum(weights) - 1) > 1e-10:
            raise ValueError('Expected explicit normalized positive target weights')
        side = worlds[0].snapshot.turn
        signature = worlds[0].private[int(side)]
        if any(w.snapshot.turn != side or w.private[int(side)] != signature or w.terminal() for w in worlds):
            raise ValueError('Root worlds must share the deciding private context and be live')
        if not actions or len(actions) != len(set(actions)) or not set(actions) <= set(signature.legal()):
            raise ValueError('Invalid root candidate set')
        self.worlds, self.weights, self.actions = tuple(worlds), tuple(weights), tuple(actions)
        self.horizon, self.rules, self.root_side = horizon, rules, side
        self.rng = random.Random(seed)
        self.rounds = self.steps = 0
        self.sums = [0.] * len(actions)
        self.square_sums = [0.] * len(actions)
        self.world_counts = [0] * len(worlds)
        self.pending = None

    def unit(self):
        if self.pending is None:
            index = categorical(tuple(range(len(self.worlds))), self.weights, self.rng.random())
            self.pending = dict(index=index, tape=[self.rng.random() for _ in range(self.horizon)],
                                action=0, state=None, depth=0, values=[])
        task = self.pending
        world = task['state']
        if world is None:
            task['state'] = self.worlds[task['index']].step(self.actions[task['action']], self.rules)
            task['depth'] = 1
            self.steps += 1
            return
        value = terminal_value(world, self.root_side)
        if value is None and task['depth'] < self.horizon:
            policy = analytic_policy(world.private[int(world.snapshot.turn)])
            action = categorical(tuple(a for a, _ in policy), tuple(p for _, p in policy),
                                 task['tape'][task['depth']])
            task['state'] = world.step(action, self.rules)
            task['depth'] += 1
            self.steps += 1
            return
        task['values'].append(0. if value is None else value)
        task['action'] += 1
        task['state'] = None
        if task['action'] == len(self.actions):
            for i, value in enumerate(task['values']):
                self.sums[i] += value
                self.square_sums[i] += value * value
            self.world_counts[task['index']] += 1
            self.rounds += 1
            self.pending = None

    def advance(self, rounds, seconds, units=None):
        began = time.monotonic()
        count = 0
        while self.rounds < rounds and time.monotonic() - began < seconds:
            if units is not None and count >= units:
                break
            self.unit()
            count += 1
        return dict(units=count, seconds=time.monotonic() - began, rounds=self.rounds)

    def snapshot(self):
        values = {a: self.sums[i] / self.rounds for i, a in enumerate(self.actions)} if self.rounds else None
        chosen = max(self.actions, key=lambda a: (values[a], -self.actions.index(a))) if values else None
        return dict(rounds=self.rounds, steps=self.steps, values=values, chosen=chosen,
                    worldCounts=self.world_counts.copy(), pending=self.pending is not None,
                    sums=self.sums.copy(), squareSums=self.square_sums.copy())
