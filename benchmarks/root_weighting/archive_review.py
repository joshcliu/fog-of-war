"""Audit a closed root-weighting qualification against original replay evidence.

No new predictions, fits or games. Reconstruct board orientation, visibility,
root identities, scored outcomes and the predeclared gate independently.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_analysis.root_likelihood_review import review as review_metrics


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def require_closed(observation, identity):
    assert observation['processPresent'] is False
    state = observation['state']
    assert state['id'] == identity and state['status'] == 'completed' and state['exitCode'] == 0
    assert observation['terminal'] is not None and observation['terminal']['failed'] is False
    assert observation['failure'] is None and observation['progress']['stage'] == 'completed'
    assert observation['portable']['passed'] and observation['independentReview']['passed']
    assert observation['gate'] is not None


def independent_gate(spec, result):
    assert result['passedExecution'] and result['privateRedactionPassed'] and result['truthOnlyPosthoc']
    names = spec['modelNames']
    assert len(names) == len(set(names)) == 2
    metrics = result['metrics']; models = {}
    for name in names:
        checks = {}
        for base in ('uniform', 'structure'):
            h = metrics['hiddenBrier']['values']; b, c = h[base]['mean'], h[name]['mean']
            gain = h[name]['gainVs' + base]
            assert all(math.isfinite(x) for x in (b, c, gain['mean'], *gain['paired95']))
            assert 0 <= c and b > 0 and len(gain['paired95']) == 2
            assert gain['paired95'][0] <= gain['paired95'][1]
            assert abs((b-c)-gain['mean']) <= 1e-12
            checks['hiddenGainVs' + base] = b-c >= spec['minimumRelativeHiddenBrierGain'] * b
            checks['positiveIntervalVs' + base] = gain['paired95'][0] > 0
            for field, label in (('occupiedBrier', 'occupied'), ('presentPlacementNll', 'presentNll')):
                v = metrics[field]['values']; x, y = v[name]['mean'], v[base]['mean']
                assert math.isfinite(x) and math.isfinite(y) and min(x, y) >= 0
                checks[label + 'NoWorseVs' + base] = x <= y
        models[name] = dict(passed=all(checks.values()), checks=checks)
    coverage = (metrics['hiddenBrier']['groups'] >= spec['minimumPairs']
                and metrics['hiddenBrier']['contexts'] >= spec['minimumContexts']
                and metrics['presentPlacementNll']['contexts'] >= spec['minimumPresentContexts'])
    return dict(passed=coverage and all(v['passed'] for v in models.values()), coverage=coverage, models=models)


def enemy_tokens(board, white):
    # Independent mapping: preserve files, flip ranks for Black's coordinate frame.
    return np.asarray([p.piece_type if (p := board.piece_at(q if white else q ^ 56))
                       and p.color != white else 0 for q in range(64)], dtype=np.uint8)


def check_prediction_binding(record, actor_row, board, side, view, arrays, minimum_ply):
    assert record['ply'] == actor_row['ply'] and record['privateEndpoint'] is True
    roots = actor_row['roots']; white = side == 'white'
    assert board.turn == white and referee.observation(board, white) == view
    assert record['roots'] == len(roots) and len(set(roots)) == len(roots)
    if not roots:
        assert record['scores'] == {} and 'rawKey' not in record
        return 0
    tokens = []
    for fen in roots:
        b = referee.FowBoard(fen)
        assert b.turn == white and referee.observation(b, white) == view
        tokens.append(enemy_tokens(b, white))
    tokens = np.stack(tokens); target = enemy_tokens(board, white)
    hidden = np.asarray([view[q if white else q ^ 56] == '?' for q in range(64)])
    key = record['rawKey']; unique = len({r.tobytes() for r in tokens})
    assert np.array_equal(tokens, arrays[key + '-tokens'])
    assert np.array_equal(target, arrays[key + '-target'])
    assert np.array_equal(hidden, arrays[key + '-hidden'])
    present = np.all(tokens == target, axis=1)
    assert record['actualPlacementPresent'] == bool(present.any())
    assert record['distinctPlacements'] == unique
    assert record['eligible'] == bool(record['ply'] >= minimum_ply and hidden.any() and unique > 1)
    for name, scores in record['scores'].items():
        mass = float(arrays[key + '-' + name + '-weights'][present].sum())
        assert abs(mass - scores['actualPlacementMass']) < 1e-12
    return len(roots)


def review(plan):
    spec = read(ROOT / plan['studyProtocol']); out = ROOT / spec['output']
    status = read(ROOT / plan['closedStatus']); require_closed(status, spec['id'])
    assert read(out / 'protocol.json') == spec and read(out / 'terminal.json') == status['terminal']
    assert read(out / 'gate.json') == status['gate']
    assert read(out / 'inputs-before.json') == read(out / 'inputs-after.json') == {**spec['hashes'], **spec['remoteHashes']}
    for path, digest in spec['hashes'].items():
        assert sha(ROOT / path) == digest, path
    artifacts = {str(p.relative_to(ROOT)): sha(p) for p in out.rglob('*') if p.is_file()}
    artifacts[plan['closedStatus']] = sha(ROOT / plan['closedStatus'])
    for stage in ('portable-linux', 'fresh-games', 'closed-predictions'):
        execution = read(out / (stage + '-worker') / 'execution.json')
        assert execution['returncode'] == 0 and execution['failure'] is None
        assert execution['seconds'] > 0
    portable_plan = read(ROOT / spec['portablePlan']); portable = read(ROOT / portable_plan['output'] / 'review.json')
    assert portable == status['portable'] and portable['passed']
    assert [r['name'] for r in portable['models']] == spec['modelNames']
    assert all(r['passed'] and r['masksExactlyEqual'] and r['interruptionsAtomic'] for r in portable['models'])
    collection = read(ROOT / spec['collectionPlan']); folder = ROOT / collection['output']
    assert read(folder / 'protocol.json') == collection and not read(folder / 'terminal.json')['failed']
    assert read(folder / 'inputs-before.json') == read(folder / 'inputs-after.json')
    package = read(folder / 'package/package-manifest.json')
    for name, info in package['files'].items():
        assert sha(folder / 'package' / name) == info['sha256'], name
    progress = read(folder / 'progress.json'); planned = collection['games']
    assert progress['status'] == 'completed' and not progress['partial']
    assert len(progress['attempts']) == len(planned) and all(r['ok'] for r in progress['attempts'])
    assert {r['id'] for r in progress['attempts']} == {g['id'] for g in planned}
    lanes = read(folder / 'hardware.json')['lanes']; cpus = [c for lane in lanes for c in lane]
    assert 1 <= len(lanes) <= collection['resources']['maximumWorkers']
    assert len(cpus) == len(set(cpus)) and all(len(lane) == collection['resources']['logicalCpusPerLane'] for lane in lanes)
    assert progress['workers'] == len(lanes)
    sealed = read(out / 'collection-sealed.json')
    for path, digest in sealed.items():
        assert sha(ROOT / path) == digest, path
    analysis = read(ROOT / spec['analysisPlan']); af = ROOT / analysis['output']
    assert read(af / 'protocol.json') == analysis
    normal = [g for g in planned if g['stage'] == 'population']
    assert analysis['gameFolders'] == [str((folder / g['id'] / 'game').relative_to(ROOT)) for g in normal]
    predictions = read(af / 'games.json'); assert [g['id'] for g in predictions] == [g['id'] for g in normal]
    by_id = {g['id']: g for g in predictions}; totals = {}; decisions = roots = 0; raw_keys = set()
    with np.load(af / 'predictions.npz', allow_pickle=False) as arrays:
        for expected in planned:
            game_folder = folder / expected['id'] / 'game'; summary = read(game_folder / 'summary.json')
            assert all(summary[k] == value for k, value in expected.items()) and summary['failure'] is None
            assert read(game_folder / 'audit.json')['passed']
            execution = read(game_folder.parent / 'execution.json')
            assert execution['returncode'] == 0 and not execution.get('error')
            assert execution['peakProcessTreeRssBytes'] <= collection['resources']['rssGateGiB'] * 1024**3
            assert execution['elapsedSeconds'] <= collection['maxGameSeconds'] + 2
            replay = read(game_folder / 'replay.json'); assert not replay.get('failedSide')
            score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if summary['color'] == 'white' else '0-1'))
            assert summary['result'] == replay['result'] and summary['reason'] == replay['reason'] and summary['score'] == score
            key = expected['stage'] + ':' + expected['opponent']; total = totals.setdefault(key, dict(games=0, points=0., failures=0))
            total['games'] += 1; total['points'] += score
            frames = replay['frames']; actor = summary['color']; rows = [json.loads(s) for s in (game_folder / 'candidate.jsonl').read_text().splitlines()]
            wanted = list(range(0 if actor == 'white' else 1, len(frames)-1, 2))
            assert [r['ply'] for r in rows] == wanted
            candidate = by_id.get(expected['id']); lookup = {r['ply']: r for r in rows}
            if candidate is not None:
                assert candidate['opponent'] == summary['opponent'] and candidate['seed'] == summary['seed']
                assert candidate['side'] == actor and candidate['score'] == score
                assert candidate['group'] == f'{summary["opponent"]}:{summary["seed"]}'
                assert [r['ply'] for r in candidate['decisions']] == wanted
                predicted = {r['ply']: r for r in candidate['decisions']}
            board = referee.FowBoard(); repetitions = Counter([referee.position_key(board)])
            assert summary['plies'] == len(frames)-1
            assert frames[0]['clocks'] == [collection['clocks'][expected['stage']]['base']] * 2
            for ply, frame in enumerate(frames):
                assert frame['ply'] == ply
                if ply:
                    move = chess.Move.from_uci(frame['move']); assert move in referee.fow_moves(board)
                    board.push(move); repetitions[referee.position_key(board)] += 1
                    previous = frames[ply-1]['clocks']; clock = frame['clocks']; turn = (ply-1) % 2
                    assert min(clock) > 0 and clock[1-turn] == previous[1-turn]
                    assert clock[turn] <= previous[turn] + collection['clocks'][expected['stage']]['increment'] + 1e-6
                assert frame['white'] == referee.observation(board, True) and frame['black'] == referee.observation(board, False)
                assert frame['board'] == ''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
                if ply in lookup:
                    row = lookup[ply]; assert row['move'] == frames[ply+1]['move']
                    assert row['arenaLogging']['droppedRecords'] == 0 and row['error'] is None
                    if candidate is not None:
                        record = predicted[ply]; roots += check_prediction_binding(record, row, board, actor, frame[actor], arrays, analysis['minimumPly']); decisions += 1
                        if record['roots']:
                            assert record['rawKey'] not in raw_keys; raw_keys.add(record['rawKey'])
            assert referee.outcome(board, repetitions) == (replay['result'], replay['reason'])
        expected_arrays = {key + suffix for key in raw_keys for suffix in ['-tokens', '-target', '-hidden', '-uniform-weights', '-structure-weights', *[f'-{name}-{kind}' for name in spec['modelNames'] for kind in ('weights', 'logp')]]}
        assert set(arrays.files) == expected_arrays
    assert totals == status['unchangedReleaseGameCounts']
    independent = review_metrics(dict(studyOutput=analysis['output'])); assert independent['passed']
    assert independent == read(out / 'independent-review.json')
    result = read(af / 'review.json'); gate = independent_gate(spec['gate'], result)
    saved_gate = read(out / 'gate.json')
    assert all(gate[k] == saved_gate[k] for k in gate)
    assert saved_gate['qualifiedForNextIntegrationDesign'] == gate['passed']
    assert all(saved_gate[k] is False for k in ('newPlayingPolicy', 'generationGateChanged', 'defaultChanged', 'arenaUpload', 'automaticStrengthGames'))
    for path, digest in artifacts.items():
        assert sha(ROOT / path) == digest, path
    return dict(integrityPassed=True,qualificationGatePassed=gate['passed'],gate=gate,gameTotals=totals,
                decisions=decisions,roots=roots,sourceBindingsReconstructed=True,allReplaysAndClocksChecked=True,
                independentWeightMetricAndGateArithmetic=True,localInputPins=len(spec['hashes']),
                remoteInputPins=len(spec['remoteHashes']),closedArtifactPins=artifacts,actualLanes=len(lanes),
                newModelInference=False,newPlayingPolicy=False,strengthEvidence=False,defaultChanged=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); a = p.parse_args()
    plan = read(a.plan); out = ROOT / plan['output']; out.mkdir(exist_ok=False); started = time.monotonic()
    def timeout(*_):
        raise TimeoutError('Closed root qualification audit wall limit')
    signal.signal(signal.SIGALRM, timeout); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path, digest in plan['hashes'].items():
                assert sha(ROOT / path) == digest, path
            result = review(plan)
            for path, digest in plan['hashes'].items():
                assert sha(ROOT / path) == digest, path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(), seconds=time.monotonic()-started)
            (out / 'review.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
            print(json.dumps({k:v for k,v in result.items() if k != 'closedArtifactPins'}, indent=2))
    except BaseException as error:
        (out / 'failure.json').write_text(json.dumps(dict(error=repr(error)), indent=2) + '\n'); raise
    finally:
        signal.alarm(0)


if __name__ == '__main__':
    main()
