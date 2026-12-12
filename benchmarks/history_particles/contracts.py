"""Mechanics qualification, not a policy or strength evaluation."""
from collections import defaultdict
import math

import chess
from research.history_particles import Query, HistorySampler, FowBoard, observation, fen
from benchmarks.history_particles.review import audit


def record(actions, side=True, initial=chess.STARTING_FEN):
    board = FowBoard(initial)
    views = [observation(board, side)]
    own = {}
    for ply, action in enumerate(actions, 1):
        if board.turn == side:
            own[str(ply)] = action
        board.push(board.parse_uci(action))
        views.append(observation(board, side))
    return dict(side='white' if side else 'black', observations=views, ownMoves=own, liveEndpoint=True)


def complete(sampler, quantum=100000):
    for _ in range(200000):
        sampler.advance(60., max_work=quantum)
        if sampler.state != 'running':
            return sampler.export()
    raise RuntimeError('Contract work ceiling exceeded')


def semantic(export):
    return {k: v for k, v in export.items() if k != 'elapsed'}


def run(seed):
    findings = {}
    # All 20 white opening moves yield the same first black observation.
    private = record(['a2a3'], side=False)
    query = Query.from_private(private)
    def tilted(_q, _h, moves):
        return tuple(9. if m == 'a2a3' else 1. for m in moves)
    weighted = HistorySampler(query, particles=2048, seed=seed, proposal=tilted, resample=False)
    result = complete(weighted)
    check = audit(private, result)
    weights = defaultdict(float)
    raw = defaultdict(int)
    for h in result['histories']:
        action = h['actions'][0]
        q = (9. if action == 'a2a3' else 1.) / 28.
        assert abs(h['logProposal'] - math.log(q)) < 1e-12
        assert abs(h['logTarget'] + math.log(20)) < 1e-12
        weights[action] += h['weight']
        raw[action] += 1
    variation = .5 * sum(abs(v - .05) for v in weights.values())
    assert len(weights) == 20 and variation < .09
    assert raw['a2a3'] / 2048 > .20
    findings['importance'] = dict(**check, totalVariation=variation,
        biasedProposalMass=raw['a2a3'] / 2048, correctedMass=weights['a2a3'])
    resampled = complete(HistorySampler(query, 2048, seed + 3, tilted))
    audit(private, resampled)
    mass = defaultdict(float)
    for h in resampled['histories']:
        assert h['weight'] == 1. / 2048
        mass[h['actions'][0]] += h['weight']
    variation_after = .5 * sum(abs(v - .05) for v in mass.values())
    assert len(mass) == 20 and variation_after < .10
    findings['importance']['resampledTotalVariation'] = variation_after

    # Two different black knight round trips share the identical endpoint, but
    # give Black different observations. A current-board map would erase one.
    transcript = record(['a2a3', 'b8c6', 'a3a4', 'c6b8'])
    alternative = record(['a2a3', 'g8f6', 'a3a4', 'f6g8'])
    assert transcript == alternative
    def loops(_q, h, moves):
        preferred = {'b8c6', 'g8f6'} if len(h.actions) == 1 else (
            {'c6b8'} if h.actions[1] == 'b8c6' else {'f6g8'})
        return tuple(1. if m in preferred else 1e-9 for m in moves)
    query = Query.from_private(transcript)
    sampler = HistorySampler(query, 64, seed + 1, loops)
    result = complete(sampler)
    check = audit(transcript, result)
    assert check['distinctHistories'] == 2 and check['distinctEndpoints'] == 1
    assert len({tuple(x['black']['observations']) for x in result['histories']}) == 2
    findings['transpositionPrivateMemories'] = check

    # Budgeted execution must resume the very same cursor and RNG stream.
    full = complete(HistorySampler(query, 32, seed + 2))
    resumed = HistorySampler(query, 32, seed + 2)
    before = semantic(resumed.export())
    resumed.advance(0.)
    resumed.advance(1., max_work=0)
    assert before == semantic(resumed.export()) and not resumed.histories()
    interrupted = complete(resumed, quantum=7)
    assert semantic(full) == semantic(interrupted)
    findings['resumption'] = audit(transcript, interrupted)

    # Public rules fixtures cover FOW castling while attacked, en passant, and
    # underpromotion. The production constructor cannot accept an arbitrary FEN.
    fixtures = [
        ('castleThroughAttack', '4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1', ['e1g1']),
        ('enPassant', '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', ['e5d6']),
        ('underpromotion', '4k3/P7/8/8/8/8/8/4K3 w - - 0 1', ['a7a8n'])]
    findings['rules'] = []
    for index, (name, initial, actions) in enumerate(fixtures):
        r = record(actions, initial=initial)
        q = Query.from_public_fixture(r, initial)
        e = complete(HistorySampler(q, 4, seed + 10 + index))
        assert e['state'] == 'complete'
        findings['rules'].append(dict(name=name, **audit(r, e, initial)))

    rejected = 0
    for bad in (dict(private, trueBoard=chess.STARTING_FEN),
                dict(private, initialFen=chess.STARTING_FEN),
                dict(transcript, ownMoves={}), dict(private, side='spectator'),
                dict(private, observations=['?' * 64])):
        try:
            Query.from_private(bad)
        except ValueError:
            rejected += 1
        else:
            raise AssertionError('Malformed/foreign field accepted')
    assert rejected == 5
    # Contradictory observation must exhaust, never manufacture or publish a board.
    bad = dict(private, observations=[private['observations'][0], '?' * 64])
    e = complete(HistorySampler(Query.from_private(bad), 8, seed + 20))
    assert e['state'] == 'exhausted' and not e['histories']
    findings['privateBoundary'] = dict(rejectedInputs=rejected, contradiction=e['state'])
    # No suffix outside the explicit private query enters either execution.
    same = Query.from_private(dict(transcript, observations=list(transcript['observations'])))
    assert semantic(complete(HistorySampler(same, 8, seed + 21))) == semantic(
        complete(HistorySampler(query, 8, seed + 21)))
    findings['passed'] = True
    return findings

