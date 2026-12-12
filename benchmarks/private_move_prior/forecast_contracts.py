"""Synthetic information-boundary and probability-flow tests; no learned model."""
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict, replace
import json
import math
from pathlib import Path
import time

import chess
import numpy as np

from referee import FowBoard, fow_moves, observation, outcome
from research.move_prior.forecast import Query, forecast, condition, score, private_view, digest, END, OTHER
from benchmarks.private_move_prior.prepare_v2 import baseline


def uniform(views):
    return [np.full(len(v.moves), 1/len(v.moves)) for v in views]


def biased(views):
    result = []
    for view in views:
        p = np.full(len(view.moves), .2/len(view.moves))
        selected = next((i for i, m in enumerate(view.moves) if m.endswith('d7')), 0)
        p[selected] += .8; result.append(p)
    return result


def expected(query, provider):
    """Slow, separate per-parent oracle without provider-view deduplication."""
    mass = defaultdict(float); labels = {}; paths = Counter()
    for fen in query.worlds:
        board = FowBoard(fen); view = private_view(board); probs = provider([view])[0]
        for move in fow_moves(board):
            child = board.copy(stack=False); child.push(move)
            key = child.fen(en_passant='xfen'); paths[key] += 1
            label = END if outcome(child, Counter()) else observation(child, query.observer)
            labels[key] = label
            mass[key] += float(probs[view.moves.index(move.uci())])/len(query.worlds)
    dist = defaultdict(float)
    for fen, value in mass.items():
        dist[labels[fen]] += .99*value
    dist[OTHER] = .01
    return dict(mass=mass, observations=dict(dist), paths=paths)


def run(binary, output):
    checks = []; output = Path(output)
    boards = [FowBoard(f) for f in ['k7/1r6/8/8/8/8/8/7K b - - 0 1',
                                    'k7/2r5/8/8/8/8/8/7K b - - 0 1']]
    assert observation(boards[0], True) == observation(boards[1], True)
    query = Query(True, 1, observation(boards[0], True),
                  tuple(b.fen(en_passant='fen') for b in boards), 'synthetic-private-prefix')
    before = deepcopy(asdict(query)); calls = []
    def native(views):
        calls.append([dict(observation=v.observation, moves=v.moves, privateFen=v.private_fen) for v in views])
        return baseline(binary, views)
    result = forecast(query, dict(analytic_uniform=uniform, analytic_biased=biased, native=native), time.monotonic()+30)
    assert result['supported'] and asdict(query) == before and not result['beliefChanged']
    assert any(r['paths'] > 1 for r in result['states'].values())
    for name, provider in [('analytic_uniform', uniform), ('analytic_biased', biased), ('native', native)]:
        oracle = expected(query, provider)
        assert set(oracle['mass']) == set(result['states'])
        assert max(abs(oracle['mass'][f]-s['mass'][name]) for f,s in result['states'].items()) < 1e-12
        assert set(oracle['observations']) == set(result['observations'][name])
        assert max(abs(p-result['observations'][name][k]) for k,p in oracle['observations'].items()) < 1e-12
    assert all(abs(p-result['observations']['analytic_uniform'][k]) < 1e-12
               for k,p in result['observations']['uniform_actions'].items())
    assert any(abs(s['mass']['distinct']-s['mass']['uniform_actions']) > 1e-6 for s in result['states'].values())
    checks += ['all transition masses equal separate per-parent oracle', 'transposition paths accumulate',
               'distinct-state and transition controls differ', 'uniform provider equals uniform-action control',
               'input sample immutable']
    reversed_query = replace(query, worlds=query.worlds[::-1])
    other = forecast(reversed_query, dict(analytic_uniform=uniform, analytic_biased=biased, native=native), time.monotonic()+30)
    for name, row in result['observations'].items():
        assert all(abs(p-other['observations'][name][k]) < 1e-12 for k,p in row.items())
    checks.append('parent permutation leaves distributions unchanged')
    for name, dist in result['observations'].items():
        assert abs(sum(dist.values())-1) < 1e-12 and dist[OTHER] == .01
    label = next(x for x in result['observations']['native'] if len(x) == 64)
    advisory = condition(result, result['queryDigest'], result['endpoint'], label)
    assert advisory['supported'] and not advisory['beliefChanged'] and not advisory['cumulativeHistoryPosterior']
    for weights in advisory['weights'].values():
        assert abs(sum(weights.values())-1) < 1e-12 and min(weights.values()) >= .5/len(weights)
    expected_fens = {f for f,s in result['states'].items() if s['label'] == label}
    assert all(set(w) == expected_fens for w in advisory['weights'].values())
    checks += ['normalized complete observation distributions', 'conditional weights preserve half-uniform support',
               'conditioning adds no states and changes no belief']
    for qhash, end, next_obs in [('wrong', result['endpoint'], label),
                                (result['queryDigest'], result['endpoint']+2, label),
                                (result['queryDigest'], result['endpoint'], 'missing-observation'),
                                (result['queryDigest'], result['endpoint'], END)]:
        miss = condition(result, qhash, end, next_obs)
        assert not miss['supported'] and miss['weights'] is None
    missed_score = score(result, 'missing-observation')
    assert not missed_score['represented'] and all(abs(s['logLoss'] + math.log(.01)) < 1e-12 for s in missed_score['scores'].values())
    checks += ['stale/missing/terminal conditioning rejected', 'absent observation receives fixed OTHER loss']
    empty = forecast(replace(query, worlds=()), dict(analytic=uniform), time.monotonic()+30)
    assert not empty['supported'] and empty['states'] is None and score(empty, label)['scores'] is None
    never = lambda _: (_ for _ in ()).throw(AssertionError('Provider should not be called'))
    timeout = forecast(query, dict(analytic=never), -1)
    assert not timeout['supported'] and timeout['states'] is None
    ticks = iter(range(1000))
    timeout_mid = forecast(query, dict(analytic=uniform), 5, clock=lambda: next(ticks))
    assert not timeout_mid['supported'] and timeout_mid['states'] is None
    checks += ['empty support not scored as success', 'deadline publishes no partial forecast']
    bad = [replace(query, ply=2), replace(query, observation='?'*64),
           replace(query, worlds=query.worlds+query.worlds[:1])]
    for q in bad:
        try: forecast(q, dict(analytic=uniform), time.monotonic()+30)
        except ValueError: pass
        else: raise AssertionError('Invalid private endpoint accepted')
    try:
        forecast(query, dict(bad=lambda vs: [np.zeros(len(v.moves)) for v in vs]), time.monotonic()+30)
    except ValueError: pass
    else: raise AssertionError('Zero-support action provider accepted')
    checks += ['incompatible/duplicate/misdated input rejected', 'invalid provider mass rejected']
    terminal_board = FowBoard('1k6/8/8/8/8/8/8/R6K b - - 0 1')
    terminal_query = Query(True, 1, observation(terminal_board, True), (terminal_board.fen(),), 'terminal-fixture')
    terminal = forecast(terminal_query, dict(analytic=uniform), time.monotonic()+30)
    assert terminal['supported'] and terminal['observations']['analytic'][END] > 0
    checks.append('king-capturable successors map to END')
    # Opponent-identical inputs despite distinct hidden observer pieces.
    hidden = [FowBoard(f) for f in ['k7/1r6/8/8/8/8/8/4R2K b - - 0 1',
                                    'k7/1r6/8/8/8/8/8/5R1K b - - 0 1']]
    v1, v2 = map(private_view, hidden)
    assert v1.observation == v2.observation and v1.moves == v2.moves and v1.private_fen == v2.private_fen
    assert np.array_equal(v1.features, v2.features) and np.array_equal(v1.actions, v2.actions)
    assert np.array_equal(*baseline(binary, [v1,v2]))
    checks.append('hidden pieces absent from opponent policy input')
    special = [FowBoard(f) for f in ['r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
                                    '7k/P7/8/8/8/8/8/7K w - - 0 1',
                                    '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1']]
    views = [private_view(b) for b in special]
    assert {'e1g1','e1c1'} <= set(views[0].moves)
    assert {'a7a8q','a7a8r','a7a8b','a7a8n'} <= set(views[1].moves)
    assert 'e5d6' in views[2].moves
    mirrored = [private_view(FowBoard(b.mirror().fen(en_passant='fen'))) for b in special]
    for a,b in zip(views, mirrored, strict=True):
        assert np.array_equal(a.features,b.features) and set(map(tuple,a.actions)) == set(map(tuple,b.actions))
    baseline(binary, views+mirrored)
    checks.append('castling/promotion/EP and both-color canonicalization')
    blocked = [private_view(FowBoard(f'7k/8/8/{p}7/P7/8/8/7K w - - 0 1')) for p in ('p','n','q')]
    assert all('a4a5' not in v.moves and v.observation[chess.A5]=='?' for v in blocked)
    priors = baseline(binary, blocked)
    assert all(np.array_equal(priors[0], p) for p in priors[1:])
    checks.append('hidden pawn blocker stays unknown and blocks phantom action')
    (output/'synthetic-forecast.json').write_text(json.dumps(result, indent=2)+'\n')
    (output/'synthetic-advisory.json').write_text(json.dumps(advisory, indent=2)+'\n')
    return dict(passed=True, checks=checks, contracts=len(checks), parentWorlds=2,
        transitions=result['transitions'], successorStates=len(result['states']),
        learnedModelCalls=0, historicalInputs=0, strengthEvidence=False, beliefChanged=False)
