"""Synthetic contracts, executed only by the locked diagnostic runner."""
from collections import Counter
from copy import deepcopy
import hashlib

import chess
from referee import FowBoard, fow_moves, position_key
from benchmarks.misty_repetition.knowledge import ExactHistory, repetition_result


def certificate(board, ply):
    digest = hashlib.sha256(f'{ply}:{board.fen()}'.encode()).hexdigest()
    return dict(ply=ply, endpoint=ply, digest=digest, currentWorlds=1,
                snapshot=dict(endpoint=ply, digest=digest, generation=ply,
                              size=1, coverage='exact'),
                roots=[board.fen(en_passant='fen')], enumerationComplete=True,
                truncated=False, droppedContinuations=0, error=None)


def rejects(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('Invalid evidence was accepted')


def synthetic_stream():
    board = FowBoard('4k3/8/8/8/8/8/8/1B5K w - - 0 1')
    moves = ('b1c2', 'e8d8', 'c2b1', 'd8e8', 'b1c2',
             'e8d8', 'c2d3', 'd8e8', 'd3c2')
    stream = []
    for ply, uci in enumerate(moves):
        move = chess.Move.from_uci(uci)
        assert move in fow_moves(board)
        if board.turn:
            stream.append((certificate(board, ply), uci))
        board.push(move)
    return stream


def run():
    checks = []
    ledger = ExactHistory(True, complete_origin=True)
    stream = synthetic_stream()
    for row, move in stream:
        ledger.observe(row)
        before = dict(ledger.counts)
        ledger.observe(deepcopy(row))
        assert dict(ledger.counts) == before
        hits = ledger.proposals()
        if row['ply'] < 8:
            assert not hits
        else:
            assert hits[move] == dict(value=0.0, reason='Threefold repetition',
                                      priorKnownOccurrences=2, witnessPlies=[1, 5])
        ledger.commit(move)
        before = dict(ledger.counts)
        ledger.commit(move)
        assert dict(ledger.counts) == before
    checks += ['known draw from private own history', 'endpoint and commit idempotence']
    rejects(lambda: ledger.commit('d3e4'))
    rejects(lambda: ledger.observe(stream[0][0]))
    checks += ['conflicting commit rejected', 'out-of-order endpoint rejected']

    for mode in ('retained', 'partial', 'truncated', 'multiple'):
        probe = ExactHistory(True, complete_origin=True)
        for original, move in stream:
            row = deepcopy(original)
            if row['ply'] == 0:
                if mode in ('retained', 'partial'):
                    row['snapshot']['coverage'] = mode
                    row['enumerationComplete'] = mode != 'partial'
                if mode == 'truncated':
                    row['truncated'] = True
                    row['droppedContinuations'] = 1
                if mode == 'multiple':
                    row['currentWorlds'] = row['snapshot']['size'] = 2
                    row['roots'].append(row['roots'][0])
            probe.observe(row)
            assert not probe.proposals()
            probe.commit(move)
        checks.append(mode + ' cannot establish the missing witness')

    for mutation in ('endpoint', 'digest', 'size', 'side'):
        row = deepcopy(stream[0][0]); probe = ExactHistory(True, complete_origin=True)
        if mutation == 'endpoint': row['snapshot']['endpoint'] += 2
        if mutation == 'digest': row['snapshot']['digest'] = 'wrong'
        if mutation == 'size': row['snapshot']['size'] += 1
        if mutation == 'side': row['roots'][0] = row['roots'][0].replace(' w ', ' b ')
        rejects(lambda: probe.observe(row))
        checks.append(mutation + ' corruption rejected')
    rejects(lambda: ExactHistory(True, complete_origin=False))
    checks.append('unverified initial support rejected')

    ep = FowBoard('k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1')
    noep = ep.copy(stack=False); noep.ep_square = None
    assert any(ep.generate_pseudo_legal_ep()) and position_key(ep) != position_key(noep)
    irrelevant = FowBoard('k3r3/8/8/3p4/8/8/8/4K3 w - d6 0 1')
    irrelevant_none = irrelevant.copy(stack=False); irrelevant_none.ep_square = None
    assert position_key(irrelevant) == position_key(irrelevant_none)
    rights = FowBoard('4k3/8/8/8/8/8/8/4K2R w K - 0 1')
    norights = rights.copy(stack=False); norights.castling_rights = 0
    assert position_key(rights) != position_key(norights)
    turn = norights.copy(stack=False); turn.turn = False
    assert position_key(turn) != position_key(norights)
    clocks = norights.copy(stack=False); clocks.halfmove_clock = 30; clocks.fullmove_number = 50
    assert position_key(clocks) == position_key(norights)
    checks += ['FoW pseudo-legal EP participates', 'irrelevant EP excluded',
               'castling rights participate', 'side participates', 'move counters excluded']

    capturable = FowBoard('4k3/8/8/8/8/8/8/4R2K w - - 0 1')
    assert repetition_result(capturable, Counter({position_key(capturable):2})) is None
    checks.append('royal terminal precedes repetition draw')
    return dict(passed=True, checks=checks, count=len(checks), newGames=0,
                nativeExecution=False, policyChanged=False)
