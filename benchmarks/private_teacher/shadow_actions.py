"""Score frozen private predictions on reached teacher positions, after inference."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.belief_value.data import read, sha
from benchmarks.compute_slot import compute_slot
from research.selfplay.private_tactics import certify


def exposed(board, uci):
    after = board.copy(stack=False)
    after.push(chess.Move.from_uci(uci))
    return after.is_attacked_by(after.turn, after.king(not after.turn))


def audit(study):
    gate = read(study / 'offline-gate.json')
    selected = read(study / 'selection.json')['validationWinner']
    assert selected['checkpoint'] == gate['selectedCheckpoint']
    predictions = study / f"test-{selected['seed']}/decisions.json"
    groups = defaultdict(list)
    for row in read(predictions):
        groups[row['family'], row['side']].append(row)
    collection = ROOT / read(study / 'protocol.json')['collection']
    splits = defaultdict(Counter)
    for spec in read(collection / 'protocol.json')['games']:
        if spec['split'] != 'test':
            continue
        folder = collection / f"game-{spec['index']:04d}"
        result = read(folder / 'result.json')
        ref = read(folder / 'referee.json')
        assert result['audit']['passed'] and result['spec'] == spec
        for side in ('white', 'black'):
            if spec['opponent'] != 'selfplay' and (side == 'white') != spec['teacherWhite']:
                continue
            private = read(folder / f'{side}-private.json')
            rows = groups.pop((spec['family'], side))
            assert len(rows) == len(private['decisions'])
            for row in rows:
                ply = row['ply']
                decision = private['decisions'][str(ply)]
                legal = decision['legal']
                scores = row['logProbabilities']
                assert len(scores) == row['legalActions'] == len(legal)
                # Break ties in private legal order for the separate greedy comparison.
                predicted = legal[max(range(len(scores)), key=scores.__getitem__)]
                played = legal[row['target']]
                assert played == decision['move'] and decision['teacher']
                view = private['observations'][ply]
                certified = [certify(view, side == 'white', move, legal).certified_loss for move in legal]
                allowed = [i for i, known_loss in enumerate(certified) if not known_loss]
                if not allowed:
                    allowed = list(range(len(legal)))
                # Referee truth is used only here, once both actions are fixed.
                board = FowBoard(ref['frames'][ply]['fen'])
                assert board.turn == (side == 'white')
                assert observation(board, board.turn) == private['observations'][ply]
                assert {m.uci() for m in fow_moves(board)} == set(legal)
                assert ref['moves'][ply] == played
                risk = {move: exposed(board, move) for move in legal}
                teacher_loses = risk[played]
                student_loses = risk[predicted]
                probabilities = [math.exp(logp) for logp in scores]
                assert math.isclose(sum(probabilities), 1.0, abs_tol=2e-6)
                exposure_mass = sum(p for move, p in zip(legal, probabilities) if risk[move])
                uniform_mass = sum(risk.values()) / len(legal)
                assert all(not known or risk[move] for move, known in zip(legal, certified))
                masked_mass = (sum(probabilities[i] * risk[legal[i]] for i in allowed) /
                               sum(probabilities[i] for i in allowed))
                names = ['all', 'eligible' if row['eligible'] else 'emergency',
                         'ply0-23' if ply < 24 else ('ply24-39' if ply < 40 else 'ply40+')]
                for name in names:
                    counts = splits[name]
                    counts['turns'] += 1
                    counts['sameMove'] += played == predicted
                    counts['teacherExposesKing'] += teacher_loses
                    counts['greedyStudentExposesKing'] += student_loses
                    counts['sampledStudentExpectedExposures'] += exposure_mass
                    counts['uniformExpectedExposures'] += uniform_mass
                    counts['privateMaskExpectedExposures'] += masked_mass
                    counts['teacherExposesGreedyAvoids'] += teacher_loses and not student_loses
                    counts['greedyExposesTeacherAvoids'] += student_loses and not teacher_loses
    assert not groups
    return dict(checkpoint=selected['checkpoint'], modelSha256=selected['sha256'],
                predictionsSha256=sha(predictions), games=64, labels=splits,
                interpretation='Descriptive one-ply counterfactuals on held-out teacher trajectories. '
                'No subsequent student decisions, whole-game result, or model selection.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    with compute_slot('private-teacher-shadow-actions'):
        report = audit(args.study)
        with args.output.open('x') as f:
            json.dump(report, f, indent=2)
            f.write('\n')
        print(json.dumps(report['labels']))
