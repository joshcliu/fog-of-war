"""Passive held-out ledger, private-history digest and loss audit.

No model invocation, training or engine calls. Float planes are independently
encoded from each player's actual observation stream for digest validation.
Full positions are used only by the referee and after decisions for loss labels.
"""
import argparse
from array import array
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from benchmarks.selfplay_foundation.audit_training import loss_evidence


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private_bytes(view, side, ply, own_move, tracker):
    """Independent serialization of the registered 23-channel private input."""
    tracker.observe(view)
    planes = array('f', [0.] * (23 * 64))
    symbols = 'PNBRQKpnbrqk'
    canonical = lambda square: square if side else square ^ 56
    for square, char in enumerate(view):
        symbol = char if side else char.swapcase()
        target = canonical(square)
        if symbol in symbols:
            planes[symbols.index(symbol) * 64 + target] = 1.
        planes[12 * 64 + target] = float(char != '?')
    if own_move:
        planes[13 * 64 + canonical(own_move.from_square)] = 1.
        planes[14 * 64 + canonical(own_move.to_square)] = 1.
        if own_move.promotion:
            channel = 14 + (None, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT).index(own_move.promotion)
            planes[channel * 64:(channel + 1) * 64] = array('f', [1.] * 64)
    rank = 0 if side else 7
    constants = {19: bool(tracker.rights & chess.BB_SQUARES[chess.square(0, rank)]),
                 20: bool(tracker.rights & chess.BB_SQUARES[chess.square(7, rank)]),
                 21: ((ply % 2) == 0) == side, 22: ply == 0}
    for channel, value in constants.items():
        planes[channel * 64:(channel + 1) * 64] = array('f', [float(value)] * 64)
    return planes.tobytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if sys.byteorder != 'little' or array('f').itemsize != 4 or chess.__version__ != '1.11.2':
        raise ValueError('Unexpected passive audit serialization/runtime')
    plan = read(args.plan)
    evaluation = ROOT / plan['evaluation']['output']
    gate = read(evaluation / 'gate.json')
    if not gate.get('passed'):
        raise ValueError('Evaluation did not complete; inspect its failed/partial evidence separately')
    if sha(evaluation / 'protocol.json') != sha(args.plan):
        raise ValueError('Evaluation protocol drift')
    for filename, digest in plan['hashes'].items():
        if sha(ROOT / filename) != digest:
            raise ValueError('Changed study input: ' + filename)
    training = read(ROOT / plan['output'] / 'gate.json')
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), engineCalls=0,
                  policyCalls=0, clocked=False, strengthEvidence=False, groups=[],
                  evidenceHashes={}, checkpointHashes={}, examples=[])
    for seed in training['seeds']:
        for version in plan['evaluation']['checkpoints']:
            cp = seed[version]
            if sha(ROOT / cp['path']) != cp['sha256']:
                raise ValueError('Changed evaluation checkpoint')
            report['checkpointHashes'][cp['path']] = cp['sha256']
            for opponent in plan['evaluation']['opponents']:
                style = opponent['style']
                filename = evaluation / f"seed-{seed['seed']}-{version}-{style}.json"
                result = read(filename)
                assert result['modelDigest'] == cp['stateDigest']
                assert result['allAllocatedGamesFinished'] and not result['clocked']
                expected = [(s, side) for s in opponent['seeds'] for side in (True, False)]
                assert [(g['seed'], g['candidateWhite']) for g in result['games']] == expected
                points = []; lengths = []; counters = Counter(); examples = set()
                first_values = []; first_value_squared_errors = []
                for game in result['games']:
                    side = game['candidateWhite']; board = FowBoard()
                    repetitions = Counter({position_key(board): 1})
                    history = hashlib.sha256(); tracker = ObservationTracker(side)
                    own_move = None; decisions = iter(game['candidateDecisions']); count = 0
                    for ply, uci in enumerate(game['moves']):
                        assert outcome(board, repetitions) is None
                        view = observation(board, side)
                        history.update(private_bytes(view, side, ply, own_move, tracker)); own_move = None
                        move = chess.Move.from_uci(uci)
                        assert move in fow_moves(board)
                        if board.turn == side:
                            record = next(decisions); count += 1
                            assert record['ply'] == ply and record['move'] == uci
                            assert record['privateHistorySha256'] == history.hexdigest()
                            assert math.isfinite(record['probability']) and 0 < record['probability'] <= 1
                            assert math.isfinite(record['value']) and -1 <= record['value'] <= 1
                            assert move in tracker.legal_moves()
                            tracker.record_move(move); own_move = move; history.update(uci.encode())
                        before = board.copy(stack=False); mover = board.turn
                        board.push(move); repetitions[position_key(board)] += 1
                    assert next(decisions, None) is None
                    actual = outcome(board, repetitions)
                    assert actual is not None and list(actual) == game['terminal']
                    assert board.fen(en_passant='fen') == game['fen'] and len(game['moves']) == game['ply']
                    white_points = {'1-0': 1., '0-1': 0., '1/2-1/2': .5}[actual[0]]
                    score = white_points if side else 1 - white_points
                    assert score == game['candidatePoints']
                    points.append(score); lengths.append(game['ply']); counters[actual[1]] += 1
                    first_value = game['candidateDecisions'][0]['value']
                    first_values.append(first_value)
                    first_value_squared_errors.append((first_value - (2 * score - 1)) ** 2)
                    counters['privateDecisionsVerified'] += count
                    label = 'win' if score == 1 else 'loss' if score == 0 else 'draw'
                    counters[label] += 1
                    evidence = None
                    if actual[1] == 'King capturable':
                        evidence = loss_evidence(before, move, board, mover)
                        if score == 0:
                            assert mover == side
                            counters['lossWithPrivatelyCertifiedDanger'] += bool(evidence['attackCertifiedByPrivateViewAfterOwnMove'])
                            counters['lossWithTruthEscape'] += bool(evidence['postDecisionTruthKingSafeAlternatives'])
                    # First of each outcome in the predetermined seed/color order.
                    if label not in examples:
                        examples.add(label)
                        report['examples'].append(dict(trainingSeed=seed['seed'], checkpoint=version,
                            opponent=style, seed=game['seed'], candidateWhite=side, outcome=label,
                            lastMoverWhite=mover, ply=game['ply'] - 1, lastMove=game['moves'][-1],
                            moves=game['moves'], lastMovePrivateEvidence=evidence))
                paired = [(points[i] + points[i + 1]) / 2 for i in range(0, len(points), 2)]
                assert result['gameCount'] == len(points) and result['points'] == sum(points)
                assert result['pairedPoints'] == paired
                report['groups'].append(dict(trainingSeed=seed['seed'], checkpoint=version,
                    opponent=style, games=len(points), points=sum(points), pairedPoints=paired,
                    meanPlies=statistics.mean(lengths), medianPlies=statistics.median(lengths),
                    meanFirstDecisionValue=statistics.mean(first_values),
                    firstDecisionValueMeanSquaredError=statistics.mean(first_value_squared_errors),
                    counters=dict(counters)))
                report['evidenceHashes'][str(filename.relative_to(ROOT))] = sha(filename)
    assert sum(g['games'] for g in report['groups']) == plan['evaluation']['expectedGames']
    for comparison in gate['learningComparisons']:
        groups = [g for g in report['groups'] if g['trainingSeed'] == comparison['trainingSeed']
                  and g['opponent'] == comparison['opponent']]
        a, b = groups
        delta = [y - x for x, y in zip(a['pairedPoints'], b['pairedPoints'])]
        assert delta == comparison['pairedScoreDifferences']
        assert statistics.mean(delta) == comparison['meanPointRateChange']
    report['passed'] = True
    report['learningSignalPassed'] = gate['learningSignalPassed']
    report['gateSha256'] = sha(evaluation / 'gate.json')
    with args.output.open('x') as f:
        json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k: report[k] for k in ('passed', 'learningSignalPassed', 'engineCalls', 'policyCalls')}))


if __name__ == '__main__':
    main()
