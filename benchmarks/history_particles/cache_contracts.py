"""Fixed-work equivalence to frozen sampler, including history-sensitive cases."""
import chess
from research.history_particles import Query, HistorySampler, fen, position_key
from research.history_particles_cached import CachedHistorySampler
from benchmarks.history_particles.contracts import record, complete
from benchmarks.history_particles.review import audit


def semantic(export):
    return {k:v for k,v in export.items() if k not in ('elapsed','cache')}


def compare(private, seed, initial=chess.STARTING_FEN, proposal=None, small_cache=False):
    query = Query.from_public_fixture(private, initial)
    kwargs = dict(position_capacity=2, transition_capacity=3) if small_cache else {}
    baseline = HistorySampler(query, 64, seed, proposal)
    candidate = CachedHistorySampler(query, 64, seed, proposal, **kwargs)
    # Pauses occur at identical logical work boundaries, including inside a
    # particle. RNG streams and complete intermediate generations must agree.
    observations = 0
    while baseline.state == 'running':
        baseline.advance(60., max_work=103)
        candidate.advance(60., max_work=103)
        assert semantic(baseline.export()) == semantic(candidate.export())
        observations += 1
        assert observations < 10000
    exported = candidate.export()
    checked = audit(private, exported, initial)
    assert exported['cache']['peakPositions'] <= candidate.position_capacity
    assert exported['cache']['peakTransitions'] <= candidate.transition_capacity
    if small_cache:
        assert exported['cache']['positionEvictions'] > 0
        assert exported['cache']['transitionEvictions'] > 0
    return dict(**checked, snapshotsCompared=observations, cache=exported['cache'])


def run(seed):
    fixtures = [
        ('openingWhite', chess.STARTING_FEN, ['a2a3','b8c6','a3a4','c6b8'], True),
        ('openingBlack', chess.STARTING_FEN, ['a2a3','b8c6','a3a4','c6b8'], False),
        ('castleThroughAttack', '4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1', ['e1g1'], True),
        ('enPassant', '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', ['e5d6'], True),
        ('underpromotion', '4k3/P7/8/8/8/8/8/4K3 w - - 0 1', ['a7a8n'], True)]
    rows = []
    for i, (name, initial, actions, side) in enumerate(fixtures):
        private = record(actions, side, initial)
        rows.append(dict(name=name, **compare(private, seed+i, initial)))
    # Proposal is explicitly path-dependent: two equal endpoints must still
    # trigger separate calls with their own full hidden histories.
    private = record(['a2a3','b8c6','a3a4','c6b8'])
    def proposal(_q, path, actions):
        preferred = {'b8c6','g8f6'} if len(path.actions) == 1 else (
            {'c6b8'} if path.actions[1] == 'b8c6' else {'f6g8'})
        return tuple(1. if m in preferred else 1e-9 for m in actions)
    path_check = compare(private, seed+10, proposal=proposal)
    assert path_check['distinctHistories'] == 2 and path_check['distinctEndpoints'] == 1
    rows.append(dict(name='historyDependentProposal', **path_check))
    rows.append(dict(name='boundedEviction', **compare(private, seed+11, small_cache=True)))

    q = Query.from_private(record([], True))
    sampler = CachedHistorySampler(q, 4, seed+12)
    facts = sampler._facts(q.initial_fen)
    assert not sampler._terminal(facts, (facts.key,))
    assert sampler._terminal(facts, (facts.key,)*3)
    assert not sampler._terminal(facts, (facts.key,))
    ep = sampler._facts('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
    no_ep = sampler._facts('4k3/8/8/3pP3/8/8/8/4K3 w - - 0 1')
    assert ep is not no_ep
    assert chess.Move.from_uci('e5d6') in ep.board.generate_pseudo_legal_moves()
    assert chess.Move.from_uci('e5d6') not in no_ep.board.generate_pseudo_legal_moves()
    rights = sampler._facts('4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1')
    no_rights = sampler._facts('4k3/8/8/8/8/8/8/R3K2R w - - 0 1')
    assert rights is not no_rights
    assert chess.Move.from_uci('e1g1') in rights.board.generate_pseudo_legal_moves()
    assert chess.Move.from_uci('e1g1') not in no_rights.board.generate_pseudo_legal_moves()
    return dict(passed=True, fixtures=rows, pathDependentRepetition=True,
                fullRightsKeys=True, noProposalCaching=True)
