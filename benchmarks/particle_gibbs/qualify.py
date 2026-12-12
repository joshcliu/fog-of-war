"""Exact finite transition-matrix checks and independent chess trajectory audit."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import itertools
import math

import chess
from research.particle_gibbs import Sweep, ChessModel, export_history
from research.history_particles import Query, FowBoard, observation, fow_moves, position_key, outcome
from benchmarks.history_particles.contracts import record


@dataclass(frozen=True)
class ToyNode:
    actions: tuple


class Toy:
    def __init__(self, tables):
        self.tables = tables
        self.end = max(map(len, tables)) + 1

    def initial(self):
        return ToyNode(())

    def options(self, node):
        return [(ToyNode(node.actions + (str(i),)), w)
                for i, w in enumerate(self.tables[node.actions]) if w > 0]


class Branch(Exception):
    def __init__(self, weights):
        total = math.fsum(weights)
        self.choices = [(i, w / total) for i, w in enumerate(weights) if w > 0]


class Scripted:
    def __init__(self, prefix):
        self.prefix, self.cursor = prefix, 0

    def pick(self, weights):
        if sum(w > 0 for w in weights) == 1:
            return next(i for i, w in enumerate(weights) if w > 0)
        if self.cursor == len(self.prefix):
            raise Branch(weights)
        i = self.prefix[self.cursor]
        self.cursor += 1
        assert weights[i] > 0
        return i


class TruncatedNegativeControl(Sweep):
    """Deliberately wrong: ancestor likelihood omits later observations/actions."""
    def _suffix(self, node):
        options = yield from self._options(node)
        return next((math.log(p) for child, p in options
                     if child.actions[-1] == self.reference[len(node.actions)]), -math.inf)


def transition(model, reference, mode, cls=Sweep):
    stack = [((), 1.)]
    mass = Counter()
    visited = 0
    while stack:
        prefix, probability = stack.pop()
        engine = cls(model, reference, particles=2, mode=mode, chooser=Scripted(prefix))
        try:
            while engine.result is None:
                engine.advance(30., max_work=100000)
        except Branch as b:
            stack.extend((prefix + (i,), probability * p) for i, p in b.choices)
        else:
            mass[engine.result.actions] += probability
        visited += 1
        if visited > 2_000_000:
            raise RuntimeError('Exact matrix enumeration protective limit')
    assert abs(math.fsum(mass.values()) - 1) < 1e-10
    return mass, visited


def stationary(model, mode, cls=Sweep):
    target = {(): 1.}
    for _ in range(model.end):
        target = {child.actions: weight * p for path, weight in target.items()
                  for child, p in model.options(ToyNode(path))}
    z = math.fsum(target.values())
    target = {path: weight / z for path, weight in target.items()}
    next_mass = Counter()
    visits = 0
    rows = []
    for path, p in sorted(target.items()):
        row, n = transition(model, path, mode, cls)
        visits += n
        for child, w in row.items():
            next_mass[child] += p * w
        rows.append(dict(reference=list(path), probabilities={' '.join(k): v for k, v in row.items()}))
    error = math.fsum(abs(next_mass[k] - p) for k, p in target.items())
    return dict(l1StationarityError=error, enumeratedRuns=visits, rows=rows,
                target={' '.join(k): v for k, v in target.items()})


def audit(private, item, initial=chess.STARTING_FEN):
    side = private['side'] == 'white'
    board = FowBoard(initial)
    counts = Counter([position_key(board)])
    views = {True: [observation(board, True)], False: [observation(board, False)]}
    target = 0.
    assert len(item['actions']) == len(private['observations']) - 1
    assert views[side][0] == private['observations'][0]
    for ply, action in enumerate(item['actions'], 1):
        assert outcome(board, counts) is None
        legal = fow_moves(board)
        move = chess.Move.from_uci(action)
        assert move in legal
        if board.turn == side:
            assert private['ownMoves'][str(ply)] == action
        else:
            target -= math.log(len(legal))
        board.push(move)
        counts[position_key(board)] += 1
        for color in (True, False):
            views[color].append(observation(board, color))
        assert views[side][-1] == private['observations'][ply]
    if private['liveEndpoint']:
        assert outcome(board, counts) is None
    assert board.fen(en_passant='fen', promoted=True) == item['fen']
    assert views[True] == item['whiteViews'] and views[False] == item['blackViews']
    assert abs(target - item['logTarget']) < 1e-10
    assert hashlib.sha256(' '.join(item['actions']).encode()).hexdigest() == item['pathId']
    return True


def finish(engine, quantum):
    while engine.result is None:
        engine.advance(30., max_work=quantum)
        if engine.operations > 1_000_000:
            raise RuntimeError('Chess qualification protective limit')
    return export_history(engine.result)


def run(plan, library):
    nonmarkov = Toy({(): [.7, .3], ('0',): [.2, .5], ('1',): [.6, .1],
                    ('0', '0'): [.1, .8], ('0', '1'): [.7, .2],
                    ('1', '0'): [.4, .1], ('1', '1'): [.05, .9]})
    dead = Toy({(): [.5, .5], ('0',): [0., 0.], ('1',): [.2, .8]})
    matrices = []
    for name, model in [('nonmarkov', nonmarkov), ('dead', dead)]:
        for mode in ('pg', 'pgas'):
            result = stationary(model, mode)
            assert result['l1StationarityError'] < 1e-10, (name, mode, result)
            matrices.append(dict(name=name, mode=mode, **result))
    negative = stationary(nonmarkov, 'pgas', TruncatedNegativeControl)
    assert negative['l1StationarityError'] > .001, negative
    fixtures = [
        ('opening-white', chess.STARTING_FEN, ['a2a3', 'b8c6', 'a3a4', 'c6b8'], True),
        ('opening-black', chess.STARTING_FEN, ['g1f3', 'd7d5', 'd2d4', 'b8c6'], False),
        ('castle', '4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1', ['e1g1'], True),
        ('ep', '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', ['e5d6'], True),
        ('promotion', '4k3/P7/8/8/8/8/8/4K3 w - - 0 1', ['a7a8n'], True)]
    rows = []
    for i, (name, initial, actions, side) in enumerate(fixtures):
        private = record(actions, side=side, initial=initial)
        query = Query.from_public_fixture(private, initial)
        for mode in ('pg', 'pgas'):
            seed = plan['contractSeed'] + i
            full = Sweep(ChessModel(query, library), actions, 8, mode, seed)
            sliced = Sweep(ChessModel(query, library), actions, 8, mode, seed)
            sliced.advance(0.); sliced.advance(1., max_work=0)
            assert sliced.operations == 0 and sliced.result is None
            a = finish(full, 100000); b = finish(sliced, 1)
            assert a == b
            assert {k:v for k,v in full.stats().items() if k!='maximumAtomicSeconds'} == {
                k:v for k,v in sliced.stats().items() if k!='maximumAtomicSeconds'}
            audit(private, a, initial)
            samples = [a]
            for k in range(1, plan['contractSweeps']):
                engine = Sweep(ChessModel(query, library), samples[-1]['actions'], 8, mode, seed + k * 100)
                item = finish(engine, 100000); audit(private, item, initial); samples.append(item)
            rows.append(dict(name=name, mode=mode, samples=samples, interruptionPassed=True))
    private = record(['a2a3'], side=False)
    engine = Sweep(ChessModel(Query.from_private(private), library), ['a2a5'], 8, 'pgas', plan['contractSeed'])
    try:
        finish(engine, 1)
    except ValueError:
        pass
    else:
        raise AssertionError('Invalid reference accepted')
    return dict(passed=True, matrices=matrices, negativeControl=negative,
                chess=rows, noCurrentHistoryFabricated=True, playingStrength=False)
