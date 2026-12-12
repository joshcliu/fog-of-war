"""Score the same two-turn plans with two different defending policies."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
import hashlib
import os
import random
import time
from types import SimpleNamespace
from unittest.mock import patch

from benchmarks.v7_alias_attack.local_check import Worker, referee, wire
from benchmarks.v7_shadow_reply.forecast import draw, reconstruct


class Unsupported(Exception):
    """At least one required private menu or sampled legal reply was unavailable."""


@dataclass(frozen=True)
class History:
    seat: str
    views: tuple
    actions: tuple  # One per ply, None when played by the other seat.

    def after(self, board, actor, move):
        sight = referee.observation(board, self.seat == 'white')
        return History(self.seat, self.views + (sight,), self.actions + (move if self.seat == actor else None,))


class PrivateQueries:
    def __init__(self, brain, engine, seed):
        self.brain = brain
        self.engine = engine
        self.seed = seed
        self.cache = {}

    def read(self, history, banks=None):
        offset = int(history.seat == 'black')
        plies = range(offset, len(history.views), 2)
        assert plies and plies[-1] == len(history.views)-1
        banks = tuple(banks) if banks is not None else (180.,) * len(plies)
        key = history, banks
        if key in self.cache:
            return self.cache[key]
        config = SimpleNamespace(brain=str(self.brain), engine=str(self.engine),
                                 seed=self.seed+1000000*offset, rounds=4)
        with patch.dict(os.environ, {'FOGITOS_PLAN_READ_TURN': str(len(plies))}):
            with closing(Worker(config, 'candidate', history.seat[0])) as worker:
                for turn, (ply, bank) in enumerate(zip(plies, banks, strict=True), 1):
                    views = history.views[max(0,ply-1):ply+1]
                    previous = history.actions[ply-2] if ply >= 2 else '-'
                    end = time.monotonic() + bank - min(2., bank*.25)
                    worker.send(wire(turn, previous, '-', bank, end, views))
                    row = worker.read(end+15)
                    assert row and row['seq'] == turn
        self.cache[key] = row
        return row


@dataclass(frozen=True)
class Trajectory:
    first: str
    board: object
    own: History
    rival: History
    repetitions: tuple
    mass: float
    pending: object = None
    score: float | None = None

    def play(self, action):
        board = self.board.copy(stack=False)
        legal = {m.uci(): m for m in referee.fow_moves(board)}
        if action not in legal:
            raise Unsupported('action missing from simulated legal menu')
        actor = 'white' if board.turn else 'black'
        board.push(legal[action])
        reps = self.repetitions + (referee.position_key(board),)
        result = referee.outcome(board, Counter(reps))
        score = None
        if result:
            score = .5 if result[0]=='1/2-1/2' else float((result[0]=='1-0') == (self.own.seat=='white'))
        return replace(self, board=board, own=self.own.after(board, actor, action),
                       rival=self.rival.after(board, actor, action), repetitions=reps,
                       score=score, pending=None)


def defend(routes, kernel, queries, seed):
    # Share the action across all plans and sampled boards that give the rival
    # the same complete transcript. A hypothetical board only runs the referee.
    groups = defaultdict(list)
    for i, route in enumerate(routes):
        if route.score is None:
            groups[route.rival].append(i)
    for history, indices in groups.items():
        legal = {m.uci() for m in referee.fow_moves(routes[indices[0]].board)}
        pooled = Counter()
        for i in indices:
            route = routes[i]
            if {m.uci() for m in referee.fow_moves(route.board)} != legal:
                raise Unsupported('identical rival transcript has inconsistent legal menus')
            for move, weight in route.pending.items():
                if move in legal:
                    pooled[move] += route.mass * weight
        target = queries.read(history)['choice']
        if target == '-' or sum(pooled.values()) <= 0:
            raise Unsupported('defender refused or native forecast has no legal mass')
        if target not in legal:
            raise ValueError('defender returned an illegal action')
        options = sorted(pooled)
        stream = hashlib.sha256(repr((seed,history)).encode()).digest()
        solver = random.Random(stream).choices(options, [pooled[m] for m in options])[0]
        for i in indices:
            routes[i] = routes[i].play(target if kernel=='target' else solver)


def evaluate(routes, kernel, queries, seed):
    routes = list(routes)
    defend(routes, kernel, queries, seed)
    for i, route in enumerate(routes):
        if route.score is not None:
            continue
        row = queries.read(route.own)
        action = row['choice']
        if action not in row.get('planReplies',{}):
            raise Unsupported('missing second-turn plan')
        child = route.play(action)
        routes[i] = replace(child, pending=row['planReplies'][action])
    defend(routes, kernel, queries, seed)
    values = Counter()
    terminal_mass = Counter()
    for route in routes:
        score = route.score
        if score is None:
            row = queries.read(route.own)
            action = row['choice']
            if action not in row.get('targetMenu', {}):
                raise Unsupported('missing private leaf value')
            utility = row['targetMenu'][action][0]
            assert -1.0001 <= utility <= 1.0001
            score = (1 + max(-1.,min(1.,utility))) / 2
        else:
            terminal_mass[route.first] += route.mass
        values[route.first] += route.mass * score
    return dict(values=values, terminalMass=terminal_mass)


def choose(own, row, queries, plan, seed):
    native = row['choice']
    menu = row.get('targetMenu', {})
    fallback = dict(native=native, target=native, solver=native)
    if native not in menu or native not in row.get('planReplies',{}):
        return fallback | {'reason':'no native root readout'}
    paths = reconstruct(own.seat, own.views, own.actions, plan['particles'], seed)
    panel = draw(paths, plan['panel'], random.Random(seed+1))
    if not panel:
        return fallback | {'reason':'no compatible trajectory'}
    rival = 'black' if own.seat=='white' else 'white'
    ranked = sorted(menu, key=lambda m:(-sum(menu[m][:2]),m))
    actions = [native] + [m for m in ranked if m != native][:2]
    routes = []
    try:
        for move in actions:
            for path in panel:
                route = Trajectory(move, path.board, own, History(rival, path.views,path.own[1:]),
                                   path.repetitions,path.weight).play(move)
                routes.append(replace(route,pending=row['planReplies'][move]))
        readings = {kernel:evaluate(routes,kernel,queries,seed+2) for kernel in ('solver','target')}
    except Unsupported as exc:
        return fallback | {'reason':str(exc), 'panel':len(panel), 'actions':actions}
    assert all(abs(sum(r.mass for r in routes if r.first==m)-1)<1e-9 for m in actions)
    decisions = {k:max(actions,key=lambda m:v['values'][m]) for k,v in readings.items()}
    return dict(native=native, **decisions, reason='complete', models=readings, panel=len(panel), actions=actions)
