"""Opt-in deterministic rules cache; never merges hidden histories.

The inherited sampler owns paths, RNG, proposal calls, particle weights and
resampling. Cached facts depend on the FULL FEN (including rights, EP, clocks
and promoted-piece bits), never just piece placements. Repetition is checked
against each path separately. No history-dependent proposal score is cached.
"""
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

import chess

from research.history_particles import (HistorySampler, FowBoard, fow_moves,
    observation, outcome, position_key, fen)


@dataclass
class Facts:
    board: FowBoard
    key: tuple
    legal: tuple | None = None
    static_terminal: bool | None = None
    views: dict = field(default_factory=dict)


class CachedHistorySampler(HistorySampler):
    def __init__(self, *args, position_capacity=4096, transition_capacity=16384, **kwargs):
        if not 1 <= position_capacity <= 65536 or not 1 <= transition_capacity <= 262144:
            raise ValueError('Invalid bounded cache capacity')
        super().__init__(*args, **kwargs)
        self.position_capacity = position_capacity
        self.transition_capacity = transition_capacity
        self.positions = OrderedDict()
        self.edges = OrderedDict()
        self.cache_stats = dict(positionHits=0, positionMisses=0, transitionHits=0,
            transitionMisses=0, positionEvictions=0, transitionEvictions=0,
            peakPositions=0, peakTransitions=0)

    def _facts(self, value):
        if value in self.positions:
            self.cache_stats['positionHits'] += 1
            self.positions.move_to_end(value)
            return self.positions[value]
        self.cache_stats['positionMisses'] += 1
        board = FowBoard(value)
        facts = Facts(board, position_key(board))
        self.positions[value] = facts
        if len(self.positions) > self.position_capacity:
            self.positions.popitem(last=False)
            self.cache_stats['positionEvictions'] += 1
        self.cache_stats['peakPositions'] = max(self.cache_stats['peakPositions'], len(self.positions))
        return facts

    @staticmethod
    def _terminal(facts, keys):
        if facts.static_terminal is None:
            # Cache only the part independent of the path's repetition counts.
            facts.static_terminal = outcome(facts.board, Counter()) is not None
        return facts.static_terminal or Counter(keys)[facts.key] >= 3

    def _begin(self):
        parent = self.particles[self.parent_index]
        facts = self._facts(parent.current_fen)
        terminal = self._terminal(facts, parent.repetition_keys)
        if terminal or self.weights[self.parent_index] <= 0:
            legal = ()
        else:
            if facts.legal is None:
                facts.legal = tuple(sorted(m.uci() for m in fow_moves(facts.board)))
            legal = facts.legal
        own = facts.board.turn == self.query.side
        moves = ((self.own[self.depth + 1],) if self.own[self.depth + 1] in legal else ()) if own else legal
        self.pending = dict(parent=parent, board=facts.board, legal_count=len(legal),
                            moves=moves, cursor=0, compatible=[], own=own)

    def _trial(self):
        task = self.pending
        action = task['moves'][task['cursor']]
        task['cursor'] += 1
        self.transitions += 1  # Same logical work counter as the uncached control.
        edge = (task['parent'].current_fen, action)
        if edge in self.edges:
            self.cache_stats['transitionHits'] += 1
            self.edges.move_to_end(edge)
            next_fen = self.edges[edge]
        else:
            self.cache_stats['transitionMisses'] += 1
            board = task['board'].copy(stack=False)
            board.push(chess.Move.from_uci(action))
            next_fen = fen(board)
            self.edges[edge] = next_fen
            if len(self.edges) > self.transition_capacity:
                self.edges.popitem(last=False)
                self.cache_stats['transitionEvictions'] += 1
            self.cache_stats['peakTransitions'] = max(self.cache_stats['peakTransitions'], len(self.edges))
        facts = self._facts(next_fen)
        if self.query.side not in facts.views:
            facts.views[self.query.side] = observation(facts.board, self.query.side)
        if facts.views[self.query.side] != self.query.observations[self.depth + 1]:
            return
        keys = task['parent'].repetition_keys + (facts.key,)
        if self.depth + 1 == len(self.query.observations) - 1 and self.query.live_endpoint:
            if self._terminal(facts, keys):
                return
        task['compatible'].append((action, next_fen, keys))

    def export(self):
        value = super().export()
        value['cache'] = dict(self.cache_stats, positions=len(self.positions),
            transitions=len(self.edges), positionCapacity=self.position_capacity,
            transitionCapacity=self.transition_capacity)
        return value
