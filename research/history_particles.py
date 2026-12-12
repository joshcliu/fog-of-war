"""Replay-valid hidden histories for future private-policy rollouts.

This is an isolated research component, not a bot default or an opponent model.
The explicit target prior chooses each hidden opponent move uniformly among its
FOW-legal moves. Recorded own actions are interventions (probability one).
Conditioning on observations does not make that prior the real opponent policy.

The proposal may inspect the supplied transcript, including later observations
within that already-observed prefix. It may never inspect the actual hidden
trajectory. Histories with the same endpoint remain distinct. Importance ratios
stored on a path are provenance, NOT posterior weights after resampling.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import random
import sys
import time
from typing import Callable

import chess

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard, fow_moves, observation, outcome, position_key


def fen(board):
    # Orthodox legal-EP serialization would erase FOW-valid rights.
    return board.fen(en_passant='fen', promoted=True)


@dataclass(frozen=True)
class Query:
    side: bool
    observations: tuple[str, ...]
    own_moves: tuple[tuple[int, str], ...]
    initial_fen: str
    live_endpoint: bool

    @classmethod
    def from_private(cls, record):
        """Production boundary: no arbitrary hidden starting board is accepted."""
        return cls._parse(record, chess.STARTING_FEN)

    @classmethod
    def from_public_fixture(cls, record, publicly_known_fen):
        """Synthetic rules fixtures only; never used to seed archived queries."""
        return cls._parse(record, publicly_known_fen)

    @classmethod
    def _parse(cls, record, initial):
        if set(record) != {'side', 'observations', 'ownMoves', 'liveEndpoint'}:
            raise ValueError('Query accepts only the four explicit private fields')
        if record['side'] not in ('white', 'black') or type(record['liveEndpoint']) is not bool:
            raise ValueError('Invalid side or live-endpoint declaration')
        observations = tuple(record['observations'])
        alphabet = set('?-PNBRQKpnbrqk')
        if not 1 <= len(observations) <= 513 or any(
                not isinstance(x, str) or len(x) != 64 or set(x) - alphabet for x in observations):
            raise ValueError('Expected every private observation, from initial position')
        board = FowBoard(initial)
        side = record['side'] == 'white'
        if observations[0] != observation(board, side):
            raise ValueError('Initial private observation disagrees with public start')
        expected = {str(p) for p in range(1, len(observations))
                    if (board.turn if p % 2 else not board.turn) == side}
        if not isinstance(record['ownMoves'], dict) or set(record['ownMoves']) != expected:
            raise ValueError('Missing, extra or misindexed recorded own action')
        moves = []
        for p, action in record['ownMoves'].items():
            move = chess.Move.from_uci(action)
            if not move or move.drop or move.uci() != action:
                raise ValueError('Invalid recorded action')
            moves.append((int(p), action))
        return cls(side, observations, tuple(sorted(moves)), fen(board), record['liveEndpoint'])

    def private_record(self):
        return dict(side='white' if self.side else 'black', observations=list(self.observations),
                    ownMoves={str(p): m for p, m in self.own_moves}, liveEndpoint=self.live_endpoint)


@dataclass(frozen=True)
class History:
    current_fen: str
    actions: tuple[str, ...]
    white_views: tuple[str, ...]
    black_views: tuple[str, ...]
    repetition_keys: tuple
    log_target: float = 0.
    log_proposal: float = 0.

    @property
    def identity(self):
        return hashlib.sha256((' '.join(self.actions)).encode()).hexdigest()

    def private_stream(self, side, initial_turn=True):
        return dict(side='white' if side else 'black',
                    observations=list(self.white_views if side else self.black_views),
                    ownMoves={str(p): m for p, m in enumerate(self.actions, 1)
                              if (initial_turn if p % 2 else not initial_turn) == side})


def initial_history(query):
    board = FowBoard(query.initial_fen)
    return History(fen(board), (), (observation(board, True),), (observation(board, False),),
                   (position_key(board),))


def normalized(log_weights):
    finite = [x for x in log_weights if math.isfinite(x)]
    if not finite:
        return []
    peak = max(finite)
    weights = [math.exp(x - peak) if math.isfinite(x) else 0. for x in log_weights]
    total = math.fsum(weights)
    return [x / total for x in weights]


def systematic_indices(weights, count, rng):
    """Keep ancestry, including distinct paths with identical current boards."""
    start = rng.random() / count
    cumulative = weights[0]
    i = 0
    indices = []
    for j in range(count):
        point = start + j / count
        while point >= cumulative and i + 1 < len(weights):
            i += 1
            cumulative += weights[i]
        indices.append(i)
    return indices


Proposal = Callable[[Query, History, tuple[str, ...]], tuple[float, ...]]


class HistorySampler:
    """Sequential importance sampling with optional per-ply resampling.

    Each particle enumerates the hidden move's compatible children incrementally,
    draws one from q, and uses p/q with p=1/number_of_all_legal_moves. With the
    uniform conditional proposal this factor is compatible_count/legal_count.
    Generation weights include previous normalized weights. Resampling resets
    population weights, while path log(p/q) is retained ONLY for audit.

    Publication requires a full current endpoint. Deadlines preserve the exact
    enumeration cursor. Bounded callbacks are required; this Python prototype
    cannot interrupt an arbitrary callback or preempt a single rule operation.
    """
    def __init__(self, query, particles=64, seed=0, proposal: Proposal | None = None, resample=True):
        if not 1 <= particles <= 4096:
            raise ValueError('Invalid particle capacity')
        self.query = query
        self.capacity = particles
        self.rng = random.Random(seed)
        self.proposal = proposal
        self.resample = resample
        self.particles = [initial_history(query)] * particles
        self.weights = [1. / particles] * particles
        self.own = dict(query.own_moves)
        self.depth = 0
        self.parent_index = 0
        self.pending = None
        self.next_particles = []
        self.next_logs = []
        self.transitions = 0
        self.work_units = 0
        self.generations = []
        self.state = 'complete' if len(query.observations) == 1 else 'running'
        self.elapsed = 0.
        if self.state == 'complete' and query.live_endpoint:
            b = FowBoard(query.initial_fen)
            if outcome(b, Counter(self.particles[0].repetition_keys)):
                self.state = 'exhausted'

    def _begin(self):
        parent = self.particles[self.parent_index]
        board = FowBoard(parent.current_fen)
        terminal = outcome(board, Counter(parent.repetition_keys))
        legal = () if terminal or self.weights[self.parent_index] <= 0 else tuple(sorted(m.uci() for m in fow_moves(board)))
        own = board.turn == self.query.side
        moves = ((self.own[self.depth + 1],) if self.own[self.depth + 1] in legal else ()) if own else legal
        self.pending = dict(parent=parent, board=board, legal_count=len(legal),
                            moves=moves, cursor=0, compatible=[], own=own)

    def _trial(self):
        task = self.pending
        action = task['moves'][task['cursor']]
        task['cursor'] += 1
        self.transitions += 1
        board = task['board'].copy(stack=False)
        board.push(chess.Move.from_uci(action))
        if observation(board, self.query.side) != self.query.observations[self.depth + 1]:
            return
        keys = task['parent'].repetition_keys + (position_key(board),)
        if self.depth + 1 == len(self.query.observations) - 1 and self.query.live_endpoint:
            if outcome(board, Counter(keys)):
                return
        task['compatible'].append((action, fen(board), keys))

    def _finish_particle(self):
        task = self.pending
        choices = task['compatible']
        if choices:
            parent = task['parent']
            log_p = log_q = 0.
            if task['own']:
                index = 0
            else:
                if self.proposal is None:
                    q = [1. / len(choices)] * len(choices)
                else:
                    scores = tuple(self.proposal(self.query, parent, tuple(c[0] for c in choices)))
                    if len(scores) != len(choices) or any(not math.isfinite(x) or x <= 0 for x in scores):
                        raise ValueError('Proposal must have finite, strictly positive support')
                    total = math.fsum(scores)
                    if not math.isfinite(total):
                        raise ValueError('Proposal mass overflow')
                    q = [x / total for x in scores]
                    if any(x <= 0 for x in q):
                        raise ValueError('Proposal normalization lost support')
                point = self.rng.random()
                index = len(q) - 1
                cumulative = 0.
                for j, mass in enumerate(q):
                    cumulative += mass
                    if point < cumulative:
                        index = j
                        break
                log_p = -math.log(task['legal_count'])
                log_q = math.log(q[index])
            action, next_fen, keys = choices[index]
            board = FowBoard(next_fen)
            child = History(next_fen, parent.actions + (action,),
                            parent.white_views + (observation(board, True),),
                            parent.black_views + (observation(board, False),), keys,
                            parent.log_target + log_p, parent.log_proposal + log_q)
            self.next_particles.append(child)
            self.next_logs.append(math.log(self.weights[self.parent_index]) + log_p - log_q)
        self.parent_index += 1
        self.pending = None

    def _finish_generation(self):
        weights = normalized(self.next_logs)
        self.depth += 1
        if not weights:
            self.state = 'exhausted'
            self.particles = []
            self.weights = []
            self.generations.append(dict(ply=self.depth, survivors=0, ess=0.))
            return
        ess = 1. / math.fsum(x * x for x in weights)
        entry = dict(ply=self.depth, survivors=len(weights), ess=ess,
                     normalizedBeforeResampling=weights)
        if self.resample:
            indices = systematic_indices(weights, self.capacity, self.rng)
            self.particles = [self.next_particles[i] for i in indices]
            self.weights = [1. / self.capacity] * self.capacity
            entry['ancestors'] = indices
        else:
            self.particles = self.next_particles
            self.weights = weights
        self.generations.append(entry)
        self.parent_index = 0
        self.next_particles = []
        self.next_logs = []
        if self.depth == len(self.query.observations) - 1:
            self.state = 'complete'

    def advance(self, seconds, max_work=1_000_000):
        if not math.isfinite(seconds) or seconds < 0 or not isinstance(max_work, int) or max_work < 0:
            raise ValueError('Invalid work allowance')
        began = time.monotonic()
        stop = began + seconds
        work = 0
        while self.state == 'running' and work < max_work and time.monotonic() < stop:
            if self.parent_index == len(self.particles):
                self._finish_generation()
            elif self.pending is None:
                self._begin()
            elif self.pending['cursor'] < len(self.pending['moves']):
                self._trial()
            else:
                self._finish_particle()
            work += 1
        duration = time.monotonic() - began
        self.elapsed += duration
        self.work_units += work
        return dict(state=self.state, completedPlies=self.depth, work=work,
                    elapsed=duration, published=len(self.histories()))

    def histories(self):
        return tuple(zip(self.particles, self.weights)) if self.state == 'complete' else ()

    def export(self):
        return dict(state=self.state, completedPlies=self.depth,
                    targetPly=len(self.query.observations) - 1, transitions=self.transitions,
                    workUnits=self.work_units, elapsed=self.elapsed, resampled=self.resample,
                    target='Uniform legal hidden actions; recorded own moves are interventions',
                    weightSemantics='Normalized particle weights; path log ratios are provenance only',
                    generations=self.generations,
                    histories=[dict(actions=list(h.actions), fen=h.current_fen, pathId=h.identity,
                        white=h.private_stream(True, FowBoard(self.query.initial_fen).turn),
                        black=h.private_stream(False, FowBoard(self.query.initial_fen).turn),
                        logTarget=h.log_target, logProposal=h.log_proposal, weight=w)
                        for h, w in self.histories()])
