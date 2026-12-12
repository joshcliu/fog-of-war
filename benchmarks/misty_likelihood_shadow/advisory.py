"""Separate observation likelihood from search danger; unsupported is explicit.

This one-step, uniform-parent diagnostic is NOT a trajectory posterior. It is
never installed in the playing bots and never changes their enumerator.
"""
from collections import Counter, defaultdict
import hashlib
import json
import math
import time


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def unavailable(reason, query_digest, endpoint):
    return dict(supported=False, reason=reason, queryDigest=query_digest,
                endpoint=endpoint, weights=None, states=[])


def forecast(query, binary, deadline):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome
    from benchmarks.misty_continuation.probe import continued
    from benchmarks.misty_observation_prior.study import policy
    start = time.monotonic()
    qhash = digest(query); endpoint = query['ply']+2
    def empty(reason):
        return unavailable(reason, qhash, endpoint)
    if time.monotonic() >= deadline:
        return empty('deadline before forecast')
    if query['censored']:
        return empty('own-post observation unavailable')
    side = query['color'] == 'white'; obs = query['observations']; move = chess.Move.from_uci(query['move'])
    assert len(obs) == query['ply']+2
    parents = {}
    for fen in query['roots']:
        b = FowBoard(fen)
        assert b.turn == side and observation(b, side) == obs[-2]
        assert move in fow_moves(b)
        after = b.copy(stack=False); after.push(move)
        if observation(after, side) == obs[-1] and continued(after):
            parents[after.fen(en_passant='xfen')] = after
    if not parents:
        return empty('no compatible sampled parent after own move')
    fens = sorted(parents); rows, model_seconds = policy(binary, fens)
    states = {}; transitions = 0
    for fen, row in zip(fens, rows, strict=True):
        if time.monotonic() >= deadline:
            return empty('deadline during forecast; partial work discarded')
        board = parents[fen]; legal = {m.uci(): m for m in fow_moves(board)}
        assert row['observation'] == observation(board, not side)
        assert set(legal) == {m['uci'] for m in row['moves']}
        assert legal, 'Delivered own-post observation must have a nonterminal opponent turn'
        assert abs(sum(m['probability'] for m in row['moves'])-1) < 1e-12
        for m in row['moves']:
            assert m['probability'] >= .2/len(legal)-1e-12
            after = board.copy(stack=False); after.push(legal[m['uci']])
            endfen = after.fen(en_passant='xfen')
            label = 'END' if outcome(after, Counter()) else observation(after, side)
            state = states.setdefault(endfen, dict(label=label, uniform=0., model=0.))
            assert state['label'] == label
            state['uniform'] += 1/(len(parents)*len(legal))
            state['model'] += m['probability']/len(parents)
            transitions += 1
    if time.monotonic() >= deadline:
        return empty('deadline after forecast; no partial publication')
    assert states and all(abs(sum(s[k] for s in states.values())-1) < 1e-10 for k in ['uniform','model'])
    return dict(supported=True, queryDigest=qhash, endpoint=endpoint, states=states,
                parentWorlds=len(parents), transitions=transitions,
                modelSeconds=model_seconds, seconds=time.monotonic()-start)


def condition(prediction, query_digest, endpoint, next_observation):
    """No belief mutation: caller receives advisory weights or an explicit miss."""
    if prediction['queryDigest'] != query_digest or prediction['endpoint'] != endpoint:
        return unavailable('stale endpoint or private prefix', query_digest, endpoint)
    if not prediction['supported']:
        return unavailable(prediction['reason'], query_digest, endpoint)
    selected = {f:s for f,s in prediction['states'].items() if s['label'] == next_observation}
    if not selected:
        return unavailable('observed successor absent from sampled support', query_digest, endpoint)
    n = len(selected); total = sum(s['model'] for s in selected.values())
    control_total = sum(s['uniform'] for s in selected.values())
    assert total > 0 and control_total > 0
    weights = {f:.5/n+.5*s['model']/total for f,s in selected.items()}
    controls = {f:s['uniform']/control_total for f,s in selected.items()}
    assert abs(sum(weights.values())-1) < 1e-10
    assert all(math.isfinite(w) and w >= .5/n for w in weights.values())
    return dict(supported=True, queryDigest=query_digest, endpoint=endpoint,
                weights=weights, uniformMoveWeights=controls, states=list(selected),
                modelEvidence=total, distinctEvidence=n/len(prediction['states']),
                uniformMoveEvidence=control_total, uniformFloor=.5/n)
