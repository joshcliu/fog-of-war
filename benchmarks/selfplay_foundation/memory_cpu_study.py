"""CPU-only private-context ablation with separate post-decision truth labels."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import statistics
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    temp = path.with_suffix('.tmp'); temp.write_text(json.dumps(value, indent=2) + '\n'); temp.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and os.uname().nodename == 'sketch5.csail.mit.edu'
    assert os.environ.get('FOW_GPU_PILOT') != '1'
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    assert resource.getrlimit(resource.RLIMIT_AS)[0] == plan['resources']['parentAddressSpaceGiB'] * 1024**3
    if os.getloadavg()[0] > plan['resources']['maxAdmissionLoad1']:
        raise RuntimeError('Host pressure exceeds CPU diagnostic admission')
    assert sorted(os.sched_getaffinity(0)) == plan['resources']['cpuAffinity']
    for name in ('.compute-slot.lock', '.source-slot.lock'):
        with (ROOT / 'results' / name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock')
    out = ROOT / plan['output']; out.mkdir(exist_ok=False); save(out / 'protocol.json', plan)
    start = time.monotonic(); progress = dict(status='initializing', cases=[], strengthEvidence=False)

    def record(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat()); save(out / 'progress.json', progress)

    def verify():
        assert time.monotonic() - start < plan['wallSeconds']
        for f, h in plan['hashes'].items(): assert sha(ROOT / f) == h, f

    try:
        verify(); record('frozen runtime and probe contracts')
        freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtime']['freezeSha256']
        (out / 'environment.txt').write_text(freeze)
        with (out / 'contracts.stdout').open('x') as stdout, (out / 'contracts.stderr').open('x') as stderr:
            result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                '-p', 'test_selfplay_memory_cpu.py', '-v'], cwd=ROOT, stdout=stdout, stderr=stderr, timeout=300)
        save(out / 'contracts.json', dict(returncode=result.returncode))
        if result.returncode: raise RuntimeError('Memory diagnostic contracts failed')
        import numpy as np
        import torch
        import chess
        from research.selfplay.bot import load
        from research.selfplay.episodes import state_digest
        from research.selfplay.private import PrivateStream
        from research.selfplay.private_policy_probe import snapshot, compare
        from benchmarks.selfplay_foundation.audit_evaluation import private_bytes
        from referee import FowBoard, fow_moves, observation, outcome, position_key
        from uniform_random import ObservationTracker
        torch.set_num_threads(1); torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False; torch.backends.cudnn.benchmark = False
        torch.set_float32_matmul_precision('highest')
        cases = json.loads((ROOT / plan['cases']).read_text())['cases']; count = 0; decisions = 0
        for entry in plan['models']:
            model = load(ROOT / entry['path']).cpu().eval(); assert state_digest(model) == entry['stateDigest']
            selected = [c for c in cases if c['originModelSha256'] == entry['sha256']]
            for case in selected:
                verify(); record('probing ' + case['id']); game = case['game']; side = game['candidateWhite']
                board = FowBoard(); repetitions = Counter({position_key(board): 1})
                stream = PrivateStream(side); tracker = ObservationTracker(side)
                private_history = []; history_hash = hashlib.sha256(); own_move = None
                recorded = iter(game['candidateDecisions']); policy_rows = []; truth_labels = []
                for ply, uci in enumerate(game['moves']):
                    assert outcome(board, repetitions) is None
                    view = observation(board, side); event = stream.observe(view)
                    independent = private_bytes(view, side, ply, own_move, tracker); own_move = None
                    assert independent == event.features.tobytes()
                    history_hash.update(independent); private_history.append(event.features)
                    move = chess.Move.from_uci(uci); assert move in fow_moves(board)
                    if board.turn == side:
                        source = next(recorded)
                        assert source['ply'] == ply and source['move'] == uci
                        assert source['privateHistorySha256'] == history_hash.hexdigest()
                        # The only model-facing arguments are private features and private legal coordinates.
                        features = np.stack(private_history)
                        snapshots = {'full': snapshot(model, features, event.actions, 'cpu')}
                        for window in plan['windows']:
                            snapshots[str(window)] = snapshot(model, features, event.actions, 'cpu', window)
                        full = snapshots['full']; chosen = event.moves.index(uci)
                        errors = [abs(full['probability'][chosen] - source['probability']), abs(full['value'] - source['value'])]
                        assert max(errors) <= plan['behaviorTolerance']
                        contrasts = {str(w): compare(full, snapshots[str(w)]) for w in plan['windows']}
                        policy_rows.append(dict(ply=ply, moves=event.moves, chosenIndex=chosen,
                            privateHistorySha256=history_hash.hexdigest(), snapshots=snapshots, comparisons=contrasts,
                            maxBehaviorError=max(errors)))

                        # Referee truth is consulted only AFTER every actor output is computed.
                        # These labels describe these exact recorded positions, not posterior risk.
                        unsafe = []
                        for action in event.moves:
                            after = board.copy(stack=False); after.push(chess.Move.from_uci(action)); king = after.king(side)
                            unsafe.append(king is None or (after.king(not side) is not None and after.is_attacked_by(not side, king)))
                        truth_labels.append(dict(ply=ply, actualPositionKingDangerByAction=unsafe,
                            chosenDanger=unsafe[chosen],
                            policyDangerMass={key: float(np.dot(row['probability'], unsafe)) for key, row in snapshots.items()},
                            greedyDanger={key: unsafe[row['topIndex']] for key, row in snapshots.items()},
                            truthOnlyLabelsNeverModelInputs=True))
                        stream.record_move(uci); tracker.record_move(move); own_move = move; history_hash.update(uci.encode())
                    board.push(move); repetitions[position_key(board)] += 1
                assert next(recorded, None) is None
                assert list(outcome(board, repetitions)) == game['terminal']
                assert board.fen(en_passant='fen') == game['fen']
                save(out / (case['id'] + '-policy.json'), dict(caseId=case['id'], modelSha256=entry['sha256'], decisions=policy_rows))
                save(out / (case['id'] + '-truth-labels.json'), dict(caseId=case['id'], decisions=truth_labels,
                    limitation='Counterfactual actual-board danger is not risk across compatible histories, a value estimate or game-strength evidence.'))
                summary = dict(id=case['id'], style=case['style'], modelSha256=entry['sha256'], decisions=len(policy_rows),
                    maxBehaviorError=max(r['maxBehaviorError'] for r in policy_rows),
                    meanByWindow={str(w): dict(totalVariation=statistics.mean(r['comparisons'][str(w)]['totalVariation'] for r in policy_rows),
                        topActionChangeFraction=statistics.mean(r['comparisons'][str(w)]['topActionChanged'] for r in policy_rows),
                        actualBoardDangerMassDifference=statistics.mean(r['policyDangerMass'][str(w)]-r['policyDangerMass']['full'] for r in truth_labels)) for w in plan['windows']},
                    fullPolicyActualBoardDangerMass=statistics.mean(r['policyDangerMass']['full'] for r in truth_labels),
                    fullGreedyActualBoardDangerFraction=statistics.mean(r['greedyDanger']['full'] for r in truth_labels),
                    actualChosenDangerFraction=statistics.mean(r['chosenDanger'] for r in truth_labels))
                progress['cases'].append(summary); count += 1; decisions += len(policy_rows)
            assert state_digest(model) == entry['stateDigest']; del model
        verify(); assert count == plan['expectedCases']
        save(out / 'gate.json', dict(passed=True, contracts=4, cases=count, decisions=decisions,
            modelWeightsChanged=False, newGames=0, strengthEvidence=False, elapsedSeconds=time.monotonic()-start,
            interpretation='Context sensitivity and post-decision actual-board danger are descriptive diagnostics; no beneficial-memory, greedification-strength or calibrated-belief claim follows.'))
        record('completed diagnostic; no policy or model selected')
    except BaseException as error:
        progress['error'] = repr(error); record('failed; preserve and stop')
        save(out / 'gate.json', dict(passed=False, error=repr(error), strengthEvidence=False)); raise


if __name__ == '__main__': main()
