"""Passive audit of learned-policy subprocess games; never invokes a policy."""
from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, make_frame, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.selfplay_foundation.audit_training import loss_evidence


def audit_game(replay, side, model_hash, isolation, memory_gib=4):
    assert not replay.get('failedSide') and not replay['warnings']
    frames = replay['frames']; count = len(frames) - 1
    assert count > 0 and replay['result'] in ('1-0', '0-1', '1/2-1/2')
    name = 'white' if side else 'black'; index = 0 if side else 1
    metrics = [json.loads(s) for s in replay['privateDiagnostics'][name].splitlines()]
    assert metrics[0]['event'] == 'startup' and metrics[0]['modelSha256'] == model_hash
    decisions = metrics[1:]; expected_plies = list(range(index, count, 2))
    assert [r['ply'] for r in decisions] == expected_plies
    by_ply = dict(zip(expected_plies, decisions))
    board = FowBoard(); repetitions = Counter({position_key(board): 1})
    tracker = ObservationTracker(side); charges = []
    for ply, frame in enumerate(frames):
        expected = make_frame(board, frame['clocks'], frame['move'])
        assert frame == expected
        if ply == count: break
        assert outcome(board, repetitions) is None
        tracker.observe(frame[name])
        move = chess.Move.from_uci(frames[ply + 1]['move'])
        assert move in fow_moves(board)
        mover_index = 0 if board.turn else 1
        before, after = frame['clocks'], frames[ply + 1]['clocks']
        cost = before[mover_index] + replay['timeControl']['incrementSeconds'] - after[mover_index]
        assert cost >= -2e-6 and after[mover_index] >= 0
        assert before[1 - mover_index] == after[1 - mover_index]
        if board.turn == side:
            row = by_ply[ply]
            assert move in tracker.legal_moves()
            assert row['event'] == 'decision' and row['source'] == 'recurrent_policy' and not row['fallback']
            assert row['move'] == move.uci() and row['legalActions'] == len(tracker.legal_moves())
            assert 0 < row['probability'] <= 1 and -1 <= row['value'] <= 1
            assert all(math.isfinite(v) for v in row.values() if isinstance(v, float))
            assert row['decisionSeconds'] >= 0 and row['observationComputeSeconds'] >= 0
            assert abs(row['clockAtPrompt'] - before[index]) <= 2e-6
            tracker.record_move(move); charges.append(cost)
        prior = board.copy(stack=False); mover = board.turn
        board.push(move); repetitions[position_key(board)] += 1
    terminal = outcome(board, repetitions)
    assert terminal == (replay['result'], replay['reason'])
    inputs = [e for e in replay['protocol']['events'] if e['direction'] == 'input' and e['side'] == name]
    observations = [e for e in inputs if len(e['text']) == 64 and set(e['text']) <= set('?-PNBRQKpnbrqk')]
    assert [(e['ply'], e['text']) for e in observations] == [(p, frames[p][name]) for p in range(expected_plies[-1] + 1)]
    assert [e['text'] for e in replay['protocol']['events'] if e['direction'] == 'output' and e['side'] == name] == ['ready'] + ['move ' + r['move'] for r in decisions]
    for color, first in (('white', 0), ('black', 1)):
        freezes = [e for e in isolation if e['side'] == color and e['operation'] == 'freeze']
        assert len(freezes) == 1 + len(range(first, count, 2))
        for e in freezes:
            assert e['sampledRssBytes'] == sum(p['rssBytes'] for p in e['processes'])
            assert e['sampledRssBytes'] < memory_gib * 1024**3
            assert all('T' in p['state'] or 'Z' in p['state'] for p in e['processes'])
    score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if side else '0-1'))
    return dict(passed=True, score=score, plies=count, privateDecisions=len(decisions),
        privateObservationsVerified=len(observations), medianChargedSeconds=statistics.median(charges),
        maxChargedSeconds=max(charges), modelCalls=0, engineCalls=0,
        lastMoveEvidence=loss_evidence(prior, move, board, mover) if terminal[1] == 'King capturable' else None)


def contracts(replay, side, model_hash, isolation):
    audit_game(replay, side, model_hash, isolation)
    name = 'white' if side else 'black'
    for fault in ('move', 'clock', 'private-view', 'source', 'model', 'isolation'):
        game = deepcopy(replay); events = deepcopy(isolation); expected_hash = model_hash
        if fault == 'move': game['frames'][1]['move'] = 'a1a1'
        elif fault == 'clock': game['frames'][1]['clocks'][0] += 100
        elif fault == 'private-view': game['frames'][0][name] = '?' * 64
        elif fault == 'source':
            rows = [json.loads(x) for x in game['privateDiagnostics'][name].splitlines()]
            rows[1]['source'] = 'fallback'; game['privateDiagnostics'][name] = '\n'.join(map(json.dumps, rows))
        elif fault == 'model': expected_hash = 'wrong'
        else: events = events[1:]
        try: audit_game(game, side, expected_hash, events)
        except (AssertionError, ValueError): pass
        else: raise AssertionError('Audit accepted corrupted ' + fault)
    return dict(passed=True, corruptionsRejected=6)
