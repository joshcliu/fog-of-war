"""Independent passive replay and probability audit; no policy or engine calls."""
import argparse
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
from benchmarks.selfplay_foundation.audit_evaluation import private_bytes
from benchmarks.selfplay_foundation.audit_training import loss_evidence
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
import chess


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def close(a, b, tolerance=1e-9):
    assert math.isfinite(a) and math.isfinite(b) and abs(a-b) <= tolerance, (a, b)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); folder = ROOT / plan['output']; gate = read(folder / 'gate.json')
    assert gate['passed'] and gate['modelWeightsChanged'] is False and gate['newGames'] == 0
    assert sha(folder / 'protocol.json') == sha(args.plan)
    for path, digest in plan['hashes'].items(): assert sha(ROOT / path) == digest, path
    cases = read(ROOT / plan['cases'])['cases']; progress = read(folder / 'progress.json')
    assert len(cases) == len(progress['cases']) == gate['cases'] == plan['expectedCases']
    assert {c['id'] for c in cases} == {c['id'] for c in progress['cases']}
    assert len(list(folder.glob('*-policy.json'))) == len(cases)
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan),
        sourcePinsVerified=len(plan['hashes']), actorCalls=0, engineCalls=0, modelUpdates=0,
        strengthEvidence=False, cases=[], groups=[], lossExamples=[], evidenceHashes={})
    for case in cases:
        game = case['game']; side = game['candidateWhite']; name = case['id']
        policy_path = folder / (name + '-policy.json'); truth_path = folder / (name + '-truth-labels.json')
        policy = read(policy_path); labels = read(truth_path)
        assert policy['caseId'] == labels['caseId'] == name and policy['modelSha256'] == case['originModelSha256']
        assert len(policy['decisions']) == len(labels['decisions']) == len(game['candidateDecisions'])
        summary = next(c for c in progress['cases'] if c['id'] == name)
        board = FowBoard(); repetitions = Counter({position_key(board): 1})
        tracker = ObservationTracker(side); digest = hashlib.sha256(); own_move = None; index = 0
        window_rows = {str(w): [] for w in plan['windows']}; danger_rows = []; max_error = 0.
        for ply, uci in enumerate(game['moves']):
            assert outcome(board, repetitions) is None
            view = observation(board, side); digest.update(private_bytes(view, side, ply, own_move, tracker)); own_move = None
            move = chess.Move.from_uci(uci); assert move in fow_moves(board)
            if board.turn == side:
                original = game['candidateDecisions'][index]; row = policy['decisions'][index]; lab = labels['decisions'][index]
                assert original['ply'] == row['ply'] == lab['ply'] == ply and original['move'] == uci
                assert original['privateHistorySha256'] == row['privateHistorySha256'] == digest.hexdigest()
                moves = sorted(m.uci() for m in tracker.legal_moves()); assert moves == row['moves']
                assert row['chosenIndex'] == moves.index(uci)
                snapshots = row['snapshots']; assert set(snapshots) == {'full', *window_rows}
                for key, sample in snapshots.items():
                    p, lp = sample['probability'], sample['logprob']; assert len(p) == len(lp) == len(moves)
                    assert all(math.isfinite(v) for v in [*p, *lp, sample['value']])
                    assert all(0 <= v <= 1 for v in p); close(sum(p), 1.)
                    raw = [math.exp(v) for v in lp]; total = sum(raw)
                    for a, b in zip(p, raw): close(a, b/total)
                    assert sample['topIndex'] == max(range(len(p)), key=p.__getitem__)
                    assert sample['eventsUsed'] == (ply+1 if key == 'full' else min(int(key), ply+1))
                full = snapshots['full']; err = max(abs(full['probability'][moves.index(uci)]-original['probability']), abs(full['value']-original['value']))
                close(err, row['maxBehaviorError']); assert err <= plan['behaviorTolerance']; max_error = max(max_error, err)
                # Labels are audited here after reading every fixed actor output. No labels enter inference.
                unsafe = []
                for action in moves:
                    after = board.copy(stack=False); after.push(chess.Move.from_uci(action)); king = after.king(side)
                    unsafe.append(king is None or (after.king(not side) is not None and after.is_attacked_by(not side, king)))
                assert lab['truthOnlyLabelsNeverModelInputs'] and lab['actualPositionKingDangerByAction'] == unsafe
                assert lab['chosenDanger'] == unsafe[moves.index(uci)]
                for key, sample in snapshots.items():
                    close(lab['policyDangerMass'][key], sum(p for p, bad in zip(sample['probability'], unsafe) if bad))
                    assert lab['greedyDanger'][key] == unsafe[sample['topIndex']]
                for key in window_rows:
                    short = snapshots[key]; comparison = row['comparisons'][key]
                    close(comparison['totalVariation'], sum(abs(a-b) for a, b in zip(full['probability'], short['probability']))/2)
                    close(comparison['klFullToTruncated'], sum(p*(a-b) for p,a,b in zip(full['probability'], full['logprob'], short['logprob'])))
                    assert comparison['topActionChanged'] == (full['topIndex'] != short['topIndex'])
                    close(comparison['valueDifference'], short['value']-full['value'])
                    window_rows[key].append(dict(totalVariation=comparison['totalVariation'],
                        topActionChangeFraction=float(comparison['topActionChanged']),
                        actualBoardDangerMassDifference=lab['policyDangerMass'][key]-lab['policyDangerMass']['full']))
                danger_rows.append(lab)
                if game['candidatePoints'] == 0 and ply == len(game['moves'])-1:
                    after = board.copy(stack=False); after.push(move)
                    report['lossExamples'].append(dict(caseId=name, style=case['style'], modelSha256=case['originModelSha256'],
                        ply=ply, chosen=uci, chosenProbability=full['probability'][moves.index(uci)],
                        greedy=moves[full['topIndex']], greedyProbability=full['probability'][full['topIndex']],
                        greedyActualBoardDanger=lab['greedyDanger']['full'], fullDangerMass=lab['policyDangerMass']['full'],
                        topByWindow={key: moves[s['topIndex']] for key,s in snapshots.items()},
                        evidence=loss_evidence(board, move, after, side)))
                tracker.record_move(move); own_move = move; digest.update(uci.encode()); index += 1
            board.push(move); repetitions[position_key(board)] += 1
        assert list(outcome(board, repetitions)) == game['terminal'] and board.fen(en_passant='fen') == game['fen']
        assert index == summary['decisions']; close(max_error, summary['maxBehaviorError'])
        for key, values in window_rows.items():
            for field in values[0]: close(statistics.mean(r[field] for r in values), summary['meanByWindow'][key][field])
        for target, source in [('fullPolicyActualBoardDangerMass', lambda r:r['policyDangerMass']['full']),
                ('fullGreedyActualBoardDangerFraction',lambda r:r['greedyDanger']['full']),('actualChosenDangerFraction',lambda r:r['chosenDanger'])]:
            close(summary[target], statistics.mean(source(r) for r in danger_rows))
        report['cases'].append(summary)
        for path in (policy_path, truth_path): report['evidenceHashes'][str(path.relative_to(ROOT))] = sha(path)
    assert sum(c['decisions'] for c in report['cases']) == gate['decisions']
    for model in plan['models']:
        assert sha(ROOT / model['path']) == model['sha256']
        for style in ('uniform', 'capture'):
            rows = [c for c in report['cases'] if c['modelSha256'] == model['sha256'] and c['style'] == style]
            losses = [r for r in report['lossExamples'] if r['modelSha256'] == model['sha256'] and r['style'] == style]
            report['groups'].append(dict(modelSha256=model['sha256'], style=style, games=len(rows),
                decisions=sum(r['decisions'] for r in rows), maxBehaviorError=max(r['maxBehaviorError'] for r in rows),
                gameMeanByWindow={str(w): {k:statistics.mean(r['meanByWindow'][str(w)][k] for r in rows)
                    for k in rows[0]['meanByWindow'][str(w)]} for w in plan['windows']},
                terminalLosses=len(losses), terminalLossesWithGreedyAlsoUnsafe=sum(r['greedyActualBoardDanger'] for r in losses),
                terminalLossesChoosingGreedy=sum(r['chosen']==r['greedy'] for r in losses)))
    report.update(passed=True, interpretation='Case-conditioned context sensitivity, not trained memory utility, belief calibration, greedy-policy strength, or causal game outcomes. All referee danger labels are post-decision actual-board checks.')
    with args.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k:report[k] for k in ['passed','sourcePinsVerified','groups','strengthEvidence']}))


if __name__ == '__main__': main()
