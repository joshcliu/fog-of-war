"""Streaming private inputs for a future two-action scorer; no bot integration.

The collected value targets use a nominal 180-second clock. Preserve that
feature convention here; actual game-clock management belongs to the caller.
Only observations and the action actually emitted may advance this stream.
"""
from copy import deepcopy
import math

from benchmarks.public_policy.private_stream import Stream


class PrivateInputs:
    def __init__(self, side):
        self.stream = Stream(side)
        self.current = None

    def observe(self, observation):
        assert isinstance(observation, str) and len(observation) == 64
        assert set(observation) <= set('?-PNBRQKpnbrqk')
        self.current = self.stream.observe(observation, 180.)

    def record(self, emitted_move):
        # Recording a proposed-but-not-played action would corrupt later rights,
        # en passant information and last-own-move features.
        self.stream.record(emitted_move)
        self.current = None

    def query(self, *, original, legal, policy, values, root_value, worlds,
              root_count, complete, truncated):
        """Return the registered pair and features, or None if unavailable.

        This constructs inputs only. It neither selects a move nor bypasses a
        controller guard, publishes a decision, or updates the controller state.
        """
        assert self.current is not None and self.stream.pending is not None
        assert list(legal) == self.current['legal']
        assert original in legal and isinstance(policy, dict) and isinstance(values, dict)
        assert type(worlds) is int and worlds >= 0
        assert type(root_count) is int and root_count >= 0
        assert type(complete) is bool and type(truncated) is bool
        assert math.isfinite(root_value)
        assert all(math.isfinite(p) and 0 <= p <= 1 for p in policy.values())
        assert all(math.isfinite(v) for v in values.values())
        if worlds == 0 or original not in policy or original not in values:
            return None
        alternatives = sorted(
            (m for m in policy if m in values and m in legal and m != original),
            key=lambda m: (-policy[m], -values[m], m))
        if not alternatives:
            return None
        actions = [original, alternatives[0]]
        entropy = -sum(p*math.log(p) for p in policy.values() if p > 0) / math.log(max(2, len(policy)))
        search = []
        for move in actions:
            probability, value = policy[move], values[move]
            search.append([value, probability, math.sqrt(probability), root_value,
                max(policy.values()), entropy, math.log1p(worlds)/math.log(262145),
                self.current['ply']/256., root_count/32., float(complete),
                float(truncated), value-root_value])
        # A caller cannot mutate the ongoing private stream through the query.
        return dict(private=deepcopy(self.current), actions=actions, search=search)
