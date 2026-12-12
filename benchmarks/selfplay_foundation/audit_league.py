"""Independent passive audit of league records; never invokes a learned model."""
from collections import Counter
import hashlib
import math

import chess
from benchmarks.selfplay_foundation.audit_evaluation import private_bytes
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker


def audit_game(game):
    side = game['learnerWhite']; assert isinstance(side, bool)
    board = FowBoard(); counts = Counter({position_key(board): 1})
    tracker = ObservationTracker(side); history = hashlib.sha256(); own_move = None
    records = iter(game['learnerDecisions']); n = 0
    for ply, uci in enumerate(game['moves']):
        assert outcome(board, counts) is None
        history.update(private_bytes(observation(board, side), side, ply, own_move, tracker))
        own_move = None; move = chess.Move.from_uci(uci)
        assert move in fow_moves(board)
        if board.turn == side:
            row = next(records); n += 1
            assert row['ply'] == ply and row['move'] == uci
            assert row['privateHistorySha256'] == history.hexdigest()
            assert math.isfinite(row['logprob']) and row['logprob'] <= 1e-6
            assert math.isfinite(row['value']) and -1 <= row['value'] <= 1
            assert move in tracker.legal_moves()
            tracker.record_move(move); own_move = move; history.update(uci.encode())
        board.push(move); counts[position_key(board)] += 1
    assert next(records, None) is None
    terminal = outcome(board, counts)
    # Referee output is a tuple in memory and a list after JSON serialization.
    assert terminal is not None and tuple(terminal) == tuple(game['terminal'])
    assert board.fen(en_passant='fen') == game['fen'] and len(game['moves']) == game['ply']
    white_points = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[terminal[0]]
    assert game['learnerPoints'] == (white_points if side else 1 - white_points)
    return n


def audit_collection(report, request, expected_digest, opponent_digests):
    assert report['complete'] and report['allInitialGamesFinished'] and report['weightsFrozen']
    assert report['opponentEpisodesTrainable'] is False
    assert report['behaviorDigest'] == expected_digest
    assert report['opponentDigests'] == opponent_digests
    assert len({s['seed'] for s in request}) == len(request)
    assert [(g['seed'], g['learnerWhite'], g['opponent']) for g in report['games']] == [
        (s['seed'], s['learnerWhite'], s['opponent']) for s in request]
    decisions = sum(audit_game(g) for g in report['games'])
    assert decisions == report['learnerDecisions']
    return dict(passed=True, games=len(request), privateDecisions=decisions,
                points=sum(g['learnerPoints'] for g in report['games']),
                outcomes=dict(Counter(g['terminal'][1] for g in report['games'])),
                engineCalls=0, policyCalls=0, strengthEvidence=False)


def audit_rules(report):
    assert report['allAllocatedGamesFinished'] and report['clocked'] is False
    points = []; n = 0
    for game in report['games']:
        translated = dict(game, learnerWhite=game['candidateWhite'], learnerPoints=game['candidatePoints'],
            learnerDecisions=[dict(r, logprob=math.log(r['probability'])) for r in game['candidateDecisions']])
        n += audit_game(translated); points.append(game['candidatePoints'])
    assert len(points) == report['gameCount'] and sum(points) == report['points']
    assert report['pairedPoints'] == [(points[i] + points[i+1])/2 for i in range(0, len(points), 2)]
    return dict(passed=True, games=len(points), privateDecisions=n, engineCalls=0, policyCalls=0)
