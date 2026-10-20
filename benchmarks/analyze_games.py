"""Post-game full-board forensics; hidden truth is never fed to a playing bot."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves


def read_metrics(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def analyze(directory):
    study = json.loads((directory / 'summary.json').read_text())
    games = []
    for record in study['games']:
        replay = json.loads((directory / record['replay']).read_text())
        candidate = record['color']
        metrics = {
            candidate: record['metrics'],
            'black' if candidate == 'white' else 'white':
                read_metrics(directory / f'{record["seed"]}-{candidate}-opponent-metrics.jsonl'),
        }
        board = FowBoard()
        counters = {'white': 0, 'black': 0}
        exposures = []
        for before, after in zip(replay['frames'], replay['frames'][1:]):
            side = board.turn
            color = 'white' if side else 'black'
            view = before[color]
            fen_before = board.fen(en_passant='fen', promoted=True)
            move = chess.Move.from_uci(after['move'])
            king = board.king(side)
            attacked_before = bool(king is not None and board.is_attacked_by(not side, king))
            # Counterfactual full-information alternatives are explanatory only:
            # a safe move on the true board need not be safe across the belief.
            safe = []
            for alternative in fow_moves(board):
                child = board.copy(stack=False)
                child.push(alternative)
                k = child.king(side)
                if k is not None and not child.is_attacked_by(not side, k):
                    safe.append(alternative.uci())
            board.push(move)
            actual = ''.join(board.piece_at(sq).symbol() if board.piece_at(sq) else '-' for sq in range(64))
            if actual != after['board']:
                raise ValueError('Replay reconstruction mismatch')
            k = board.king(side)
            attackers = list(board.attackers(not side, k)) if k is not None else []
            index = counters[color]
            metric = metrics[color][index] if index < len(metrics[color]) else {}
            if metric and metric.get('move') != after['move']:
                raise ValueError('Metrics/move alignment mismatch')
            counters[color] += 1
            if attackers or k is None:
                exposures.append({
                    'ply': after['ply'], 'color': color, 'move': after['move'],
                    'kingWasAlreadyAttacked': attacked_before,
                    'attackers': [{'square': chess.square_name(sq),
                                   'piece': board.piece_at(sq).symbol(),
                                   'visibleBeforeMove': view[sq] != '?'} for sq in attackers],
                    'safeMovesOnActualBoard': safe,
                    'metrics': metric, 'priorObservation': view,
                    'boardBeforeFen': fen_before,
                })
        games.append({
            **{k: record[k] for k in ('seed', 'color', 'score', 'reason', 'failure', 'plies')},
            'privateDiagnostics': replay.get('privateDiagnostics', {}),
            'exposures': exposures,
            'candidateDecisions': len(record['metrics']),
            'candidateFallbacks': sum(m.get('fallback', False) for m in record['metrics']),
            'candidateDepletedDecisions': sum(m.get('depleted', False) for m in record['metrics']),
            'candidateReductions': max((m.get('reductions', 0) for m in record['metrics']), default=0),
            'candidateMaxDecisionSeconds': max((m.get('decisionSeconds', 0) for m in record['metrics']), default=0),
        })
    losses = [e for g in games for e in g['exposures'] if e['color'] == g['color']]
    return {
        'study': str(directory), 'matchSummary': study['summary'],
        'forensicSummary': {
            'candidateKingExposureLosses': len(losses),
            'exposureLossesWithHiddenAttacker': sum(any(not a['visibleBeforeMove'] for a in e['attackers']) for e in losses),
            'exposureLossesDuringFallback': sum(e['metrics'].get('fallback', False) for e in losses),
            'exposureLossesAfterApproximation': sum(e['metrics'].get('approximateBelief', False) for e in losses),
            'candidateFallbacks': sum(g['candidateFallbacks'] for g in games),
            'candidateDecisions': sum(g['candidateDecisions'] for g in games),
        },
        'games': games,
        'qualification': 'Attackers and safe alternatives use referee truth after the game. '
                         'A full-information safe alternative is not necessarily identifiable from private evidence.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = analyze(args.directory)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report['forensicSummary'], indent=2))
    for game in report['games']:
        for exposure in game['exposures']:
            print(game['seed'], game['color'], exposure['color'], exposure['ply'],
                  exposure['move'], exposure['attackers'],
                  'fallback:', exposure['metrics'].get('fallback'),
                  'belief:', exposure['metrics'].get('positions'),
                  'safe in truth:', len(exposure['safeMovesOnActualBoard']))
