"""One-step observation forecasts over a supplied private belief sample.

Only hypothetical worlds from the player's retained belief enter this module.
Policy providers see the hypothetical opponent's permitted current view only.
The API never accepts the actual opponent move, next observation or referee
board. This is an advisory, not a cumulative posterior or belief repair.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
import hashlib
import json
import math
import time

import chess
import numpy as np

from .private import encode
from referee import FowBoard, fow_moves, observation, outcome

OTHER = 'OTHER'
END = 'END'
OBSERVATION_FLOOR = .01
POSTERIOR_UNIFORM_MIX = .5


@dataclass(frozen=True)
class Query:
    observer: bool
    ply: int
    observation: str
    worlds: tuple[str, ...]
    private_prefix_digest: str


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def private_view(board):
    """Strip a hypothetical world to the acting player's model inputs."""
    side = board.turn; view = observation(board, side); legal = fow_moves(board)
    if not legal:
        raise ValueError('Terminal opponent has no action distribution')
    rank = chess.BB_RANK_1 if side else chess.BB_RANK_8
    rights = board.clean_castling_rights() & rank
    visible = FowBoard(None); visible.turn = side; visible.castling_rights = rights
    for square, symbol in enumerate(view):
        if symbol not in '?-':
            visible.set_piece_at(square, chess.Piece.from_symbol(symbol))
    # EP is passed only when an available action exposes it. Hidden enemy
    # rights, clocks and counters never enter the policy-facing FEN.
    visible.ep_square = board.ep_square if any(board.is_en_passant(m) for m in legal) else None
    return encode(view, side, rights, legal, visible.fen(en_passant='fen'))


def _probabilities(values, views):
    if len(values) != len(views):
        raise ValueError('Provider omitted a private view')
    result = []
    for probs, view in zip(values, views, strict=True):
        p = np.asarray(probs, dtype=np.float64)
        if p.shape != (len(view.moves),) or not np.isfinite(p).all():
            raise ValueError('Invalid action probabilities')
        if abs(float(p.sum()) - 1) > 2e-6 or (p < .2 / len(p) - 1e-7).any():
            raise ValueError('Provider violated normalization or the support floor')
        # Float32 inference can differ from one by a few ulps. Preserve support
        # and normalize once before summing thousands of transition masses.
        result.append(p / p.sum())
    return result


def unavailable(query, reason):
    return dict(supported=False, reason=reason, queryDigest=digest(asdict(query)),
                endpoint=query.ply + 1, states=None, observations=None)


def forecast(query, providers, deadline, clock=time.monotonic):
    """Evaluate all supplied worlds or publish no partial forecast.

Providers map a name to a callable accepting only a list of private View objects.
Both learned seeds must remain separate providers in any historical study.
Uniform-parent/uniform-action and uniform-distinct-state controls are automatic.
"""
    if not isinstance(query, Query) or not isinstance(query.observer, bool):
        raise ValueError('Explicit observer and private query required')
    if query.ply < 0 or (query.ply % 2 == 0) == query.observer:
        raise ValueError('Forecast must begin on the opponent turn')
    if len(query.observation) != 64 or not query.private_prefix_digest:
        raise ValueError('Private observation/prefix missing')
    if set(providers) & {'distinct', 'uniform_actions'} or not providers:
        raise ValueError('Providers need distinct names separate from controls')
    if len(query.worlds) > 256 or len(set(query.worlds)) != len(query.worlds):
        raise ValueError('Expected at most256distinct sampled worlds')
    if clock() >= deadline:
        return unavailable(query, 'deadline before forecast')
    if not query.worlds:
        return unavailable(query, 'empty retained sample')
    parents = []; removed = 0
    for fen in query.worlds:
        board = FowBoard(fen)
        if board.turn == query.observer or observation(board, query.observer) != query.observation:
            raise ValueError('World does not match the supplied private endpoint')
        # Receipt of an opponent turn establishes only that play continued.
        # Repetition history is not known; do not invent or use it here.
        if outcome(board, Counter()) is not None:
            removed += 1
            continue
        parents.append(board)
    if not parents:
        return unavailable(query, 'no continuing compatible parent')
    views = [private_view(b) for b in parents]
    key = lambda v: digest(dict(features=v.features.tolist(), actions=v.actions.tolist()))
    keys = [key(v) for v in views]
    representatives = {}; indexes = []
    for i, k in enumerate(keys):
        if k not in representatives:
            representatives[k] = len(indexes); indexes.append(i)
    unique_views = [views[i] for i in indexes]
    priors = {}
    for name, provider in providers.items():
        if clock() >= deadline:
            return unavailable(query, 'deadline before policy batch')
        predicted = _probabilities(provider(unique_views), unique_views)
        priors[name] = [predicted[representatives[k]] for k in keys]
    states = {}; transitions = 0; names = ['uniform_actions', *providers]
    for i, (board, view) in enumerate(zip(parents, views, strict=True)):
        for j, uci in enumerate(view.moves):
            if clock() >= deadline:
                return unavailable(query, 'deadline during transition enumeration')
            child = board.copy(stack=False); child.push(chess.Move.from_uci(uci))
            label = END if outcome(child, Counter()) is not None else observation(child, query.observer)
            fen = child.fen(en_passant='xfen')
            if fen not in states:
                states[fen] = dict(label=label, mass={name: 0. for name in names}, paths=0)
            state = states[fen]
            if state['label'] != label:
                raise ValueError('Transposed state changed its observation')
            state['mass']['uniform_actions'] += 1 / (len(parents) * len(view.moves))
            for name in providers:
                state['mass'][name] += priors[name][i][j] / len(parents)
            state['paths'] += 1; transitions += 1
    if clock() >= deadline:
        return unavailable(query, 'deadline after complete enumeration')
    if not states:
        return unavailable(query, 'empty successor set')
    for state in states.values():
        state['mass']['distinct'] = 1 / len(states)
    observations = {}
    for name in ['distinct', *names]:
        mass = defaultdict(float)
        total = sum(s['mass'][name] for s in states.values())
        if abs(total - 1) > 1e-10:
            raise ValueError('Transition mass lost')
        for state in states.values():
            mass[state['label']] += (1 - OBSERVATION_FLOOR) * state['mass'][name]
        mass[OTHER] = OBSERVATION_FLOOR
        observations[name] = dict(mass)
    return dict(supported=True, queryDigest=digest(asdict(query)), endpoint=query.ply + 1,
        parentWorlds=len(parents), removedTerminalParents=removed,
        uniqueOpponentViews=len(unique_views), transitions=transitions, states=states,
        observations=observations, repetitionHistoryModeled=False, beliefChanged=False)


def condition(prediction, query_digest, endpoint, next_observation):
    """Return a one-step soft advisory; never add, prune or mutate a belief."""
    if prediction['queryDigest'] != query_digest or prediction['endpoint'] != endpoint:
        return dict(supported=False, reason='stale private endpoint', weights=None)
    if not prediction['supported']:
        return dict(supported=False, reason=prediction['reason'], weights=None)
    if next_observation == END:
        return dict(supported=False, reason='game ended; no next decision', weights=None)
    states = {f: s for f, s in prediction['states'].items() if s['label'] == next_observation}
    if not states:
        return dict(supported=False, reason='observed successor absent from sample', weights=None)
    result = {}
    for name in prediction['observations']:
        total = sum(s['mass'][name] for s in states.values())
        result[name] = {f: POSTERIOR_UNIFORM_MIX / len(states)
                       + (1 - POSTERIOR_UNIFORM_MIX) * s['mass'][name] / total
                       for f, s in states.items()}
    return dict(supported=True, queryDigest=query_digest, endpoint=endpoint,
        weights=result, uniformMix=POSTERIOR_UNIFORM_MIX, states=len(states),
        beliefChanged=False, cumulativeHistoryPosterior=False)


def score(prediction, actual_observation):
    """Missing support is explicit, never scored as a perfect all-OTHER forecast."""
    if not prediction['supported']:
        return dict(supported=False, scores=None, reason=prediction['reason'])
    scores = {}
    for name, dist in prediction['observations'].items():
        label = actual_observation if actual_observation in dist else OTHER
        p = dist[label]
        scores[name] = dict(logLoss=-math.log(p), probability=p,
            brier=1 - 2 * p + sum(x*x for x in dist.values()), bucket=label)
    return dict(supported=True, scores=scores, represented=actual_observation in next(iter(prediction['observations'].values())))
