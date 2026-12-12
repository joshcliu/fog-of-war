"""Experimental append-only histories for private rollouts; default-off.

The target prior is uniform legal hidden actions, not a learned opponent model.
All received prefixes are live. Conditioning on liveness at every supplied ply
is identical in the streaming and cold controls. Exhaustion never silently resets.
"""
from collections import Counter
from research.history_particles_native import NativeHistorySampler
from research.private_rollouts import PrivateInput, World
import chess


class StreamingBelief(NativeHistorySampler):
    def __init__(self, query, particles, seed, *, library):
        super().__init__(query, particles, seed, library=library, lookahead=False)

    def extend(self, query):
        old = self.query
        if query.side != old.side or query.initial_fen != old.initial_fen or not query.live_endpoint:
            raise ValueError('Stream identity or liveness changed')
        if len(query.observations) < len(old.observations) or query.observations[:len(old.observations)] != old.observations:
            raise ValueError('Private observations are not append-only')
        if query.own_moves[:len(old.own_moves)] != old.own_moves:
            raise ValueError('Recorded own actions changed')
        self.query, self.own = query, dict(query.own_moves)
        if self.state == 'complete' and self.depth < len(query.observations) - 1:
            self.state = 'running'
        # Running cursors keep their place. Exhausted streams stay exhausted.

    def _trial(self):
        task = self.pending
        action = task['moves'][task['cursor']]
        task['cursor'] += 1
        self.transitions += 1
        facts = task['children'][action].child
        if facts.view(self.query.side) != self.query.observations[self.depth + 1]:
            return
        keys = task['parent'].repetition_keys + (facts.key,)
        if facts.terminal or Counter(keys)[facts.key] >= 3:
            return
        task['compatible'].append((action, facts.fen.decode(), keys))


def endpoint_world(query, history, rules):
    """Adapt an internally sampled path; full replay is independently audited.

    Root preparation remains charged. This trusts only the sampler's certified
    path, not arbitrary arena truth. The function is not a public board API.
    """
    depth = len(history.actions)
    if depth != len(query.observations) - 1:
        raise ValueError('Stale sampled history')
    if history.private_stream(query.side)['observations'] != list(query.observations):
        raise ValueError('Sample does not match the supplied private transcript')
    snapshot, _ = rules.expand(history.current_fen)
    assert snapshot.key == history.repetition_keys[-1]
    assert snapshot.views == (history.black_views[-1], history.white_views[-1])
    contexts = []
    for side, views in ((False, history.black_views), (True, history.white_views)):
        moves = history.actions[0 if side else 1::2]
        contexts.append(PrivateInput(side, views[-1], views[-2] if depth else None,
            snapshot.key[2] & (chess.BB_RANK_1 if side else chess.BB_RANK_8),
            moves[-1] if moves else None, depth))
    return World(snapshot, tuple(contexts), history.repetition_keys, history.actions)
