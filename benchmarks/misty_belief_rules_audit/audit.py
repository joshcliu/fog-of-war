"""Postgame rule/observation audit; never a playable policy or strength test.

Each one-ply diagnostic starts from the referee's previous full state. This
oracle input is confined to this audit, never supplied to a bot decision.
The native updater receives the observer's private observation and, only for
an own move, its recorded action. Check that the actual successor survives.
No Stockfish, search, build, training, repair or game is launched.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')


def remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError('Registered diagnostic runtime exhausted')
    return left


def one_step(before, actual_after, side, move, observation, seed, deadline):
    # Imports are delayed until the exact frozen runtime has been verified.
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from referee import FowBoard, position_key

    enumerator = LedgerEnumerator(side, seed, initial_fens=[before.fen(en_passant='fen')])
    if before.turn == side:
        enumerator.update_own_move(move, observation)
    else:
        enumerator.update_opp_move(observation)
    started = time.monotonic()
    enumerator.advance(min(deadline, started + 1.0))
    stats = enumerator.native.stats()
    if not stats[3] or stats[4]:
        raise RuntimeError('One-ply oracle audit did not finish without truncation')
    outputs = list(enumerator.iter_positions())
    target = position_key(actual_after)
    matches = [fen for fen in outputs if position_key(FowBoard(fen)) == target]
    return dict(actualSuccessorRetained=bool(matches), successorCount=len(outputs),
                matchedStates=matches, seconds=time.monotonic()-started,
                transitions=stats[6], finished=True, truncated=False)


def controls(deadline):
    import chess
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory

    before = FowBoard()
    move = chess.Move.from_uci('e2e4')
    after = before.copy(stack=False)
    after.push(move)
    rows = []
    for side in (chess.WHITE, chess.BLACK):
        history = PrivateHistory(side)
        history.accept(observation(before, side))
        obs = history.accept(observation(after, side))
        row = one_step(before, after, side, move, obs, 0, deadline)
        assert row['actualSuccessorRetained']
        rows.append(dict(control='ordinary-double-pawn-'+str(side), **row))
    history = PrivateHistory(chess.WHITE)
    history.accept(observation(before, chess.WHITE))
    obs = history.accept(observation(after, chess.WHITE))
    row = one_step(before, after, chess.WHITE, chess.Move.from_uci('e2e3'), obs, 0, deadline)
    assert not row['actualSuccessorRetained']
    rows.append(dict(control='wrong-recorded-own-move', **row))
    text = list(observation(after, chess.WHITE))
    assert text[chess.E4] == 'P'
    text[chess.E4] = 'Q'
    history = PrivateHistory(chess.WHITE)
    history.accept(observation(before, chess.WHITE))
    row = one_step(before, after, chess.WHITE, move,
                   history.accept(''.join(text)), 0, deadline)
    assert not row['actualSuccessorRetained']
    rows.append(dict(control='wrong-visible-own-piece', **row))
    return rows


def audit_replay(path, seed, deadline):
    import chess
    from referee import FowBoard, make_frame
    from benchmarks.misty_bridge.adapter import PrivateHistory

    replay = read(path)
    assert not replay.get('failedSide') and not replay['protocol'].get('truncated')
    frames = replay['frames']
    wire = {}
    for event in replay['protocol']['events']:
        text = event['text']
        if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            key = event['ply'], event['side']
            assert key not in wire and text == frames[event['ply']][event['side']]
            wire[key] = text
    # The terminal frame is generated for the replay but is not sent to bots.
    expected = {(p, side) for p in range(len(frames)-1) for side in ('white', 'black')}
    assert set(wire) == expected
    board = FowBoard()
    histories = {side: PrivateHistory(side == 'white') for side in ('white', 'black')}
    for side, history in histories.items():
        history.accept(wire[0, side])
    rows = []
    for ply, frame in enumerate(frames):
        remaining(deadline)
        # Reconstruct referee truth independently from its recorded actions;
        # never reconstruct missing state by guessing from a 64-square board.
        actual = make_frame(board, frame['clocks'], frame['move'])
        assert actual == frame, (path.name, ply, 'referee reconstruction')
        if ply == len(frames)-1:
            break
        previous = board.copy(stack=False)
        move = board.parse_uci(frames[ply+1]['move'])
        board.push(move)
        if ply+1 == len(frames)-1:
            continue  # No delivered observation; the next loop still checks truth.
        for side, history in histories.items():
            obs = history.accept(wire[ply+1, side])
            result = one_step(previous, board, side == 'white', move, obs, seed, deadline)
            rows.append(dict(ply=ply+1, side=side, ownMove=previous.turn == (side == 'white'),
                             **result))
    assert len(rows) == 2*max(0, len(frames)-2)
    return dict(replay=str(path.relative_to(ROOT)), sha256=sha(path),
                transitions=len(rows), mismatches=sum(not r['actualSuccessorRetained'] for r in rows),
                rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT / plan['output']
    assert out.resolve().is_relative_to(ROOT/'results') and not out.exists()
    with compute_slot(plan['id']):
        verify_files(plan)
        state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
        assert state['status'] == 'completed' and state['exitCode'] == 0
        process = Path('/proc')/str(state['pid'])/'cmdline'
        assert not process.exists() or plan['afterJob'].encode() not in process.read_bytes()
        manifest = read(ROOT/plan['manifest'])
        assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
        verify_files(manifest)
        identity = read(ROOT/plan['frozenIdentity'])
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        study = read(ROOT/plan['studyPlan'])
        progress = read(ROOT/study['output']/'progress.json')
        assert progress['status'] == 'complete; review before packaging or upload'
        # Exact schedule, including smoke; no outcome-based selection.
        cases = []
        for stage, pairs in [('smoke', 1), ('screen', 10)]:
            for i in range(pairs):
                for opponent in study['opponents']:
                    seed = study['opponents'][opponent][stage+'SeedStart']+i
                    for color in ('black', 'white'):
                        cases.append((stage, opponent, seed, color))
        assert len(cases) == 44
        attempts = progress['attempts']
        expected = set(cases)
        actual = [(a['stage'],a['opponent'],a['seed'],a['color']) for a in attempts]
        assert len(actual) == len(set(actual)) == len(expected) and set(actual) == expected
        assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
        out.mkdir(parents=True, exist_ok=False)
        report = dict(passed=False, createdAt=datetime.now(timezone.utc).isoformat(),
                      botDecisions=0, strengthGames=0, stockfishLaunched=False,
                      oracleInput='Previous referee state, confined to postgame rule audit',
                      candidateChanged=False, games=[])
        deadline = time.monotonic()+plan['resources']['maximumRuntimeSeconds']
        os.environ.update(RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1', MALLOC_ARENA_MAX='2')
        sys.path[:0] = [manifest['source']+'/src', str(ROOT/'vendor/mit-starter')]
        try:
            report['controls'] = controls(deadline)
            save(out/'controls.json', report['controls'])
            for stage, opponent, seed, color in cases:
                folder = ROOT/study['output']/'matches'/f'{stage}-{opponent}-{seed}-{color}'/'game'
                game = read(folder/'summary.json')['games'][0]
                assert (game['opponent'],game['seed'],game['color']) == (opponent,seed,color)
                audit = read(folder/'audit.json')
                assert audit['passed'] and not game['failure']
                result = audit_replay(folder/game['replay'], seed, deadline)
                result.update(stage=stage, opponent=opponent, seed=seed, color=color)
                save(out/f'{stage}-{opponent}-{seed}-{color}.json', result)
                report['games'].append({k:v for k,v in result.items() if k != 'rows'})
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            report['transitions'] = sum(g['transitions'] for g in report['games'])
            report['mismatches'] = sum(g['mismatches'] for g in report['games'])
            report['passed'] = len(report['games']) == 44 and report['mismatches'] == 0
            report['limitations'] = [
                'Passing checks one-ply actual-trajectory compatibility, not completeness of a retained belief.',
                'Each step is reseeded from oracle truth; this cannot measure long-horizon support survival or recovery.',
                'No alternative policy is scored and no candidate may use this oracle input.',
                'Position comparison includes pieces, turn, castling rights and capturable en passant; move counters are excluded.',
                'Semantic mismatches are collected across the fixed corpus; invalid input or execution errors stop immediately.']
        except BaseException as error:
            report['error'] = repr(error)
            raise
        finally:
            report['completedAt'] = datetime.now(timezone.utc).isoformat()
            save(out/'summary.json', report)
        if not report['passed']:
            raise SystemExit('Preserved rule mismatches; review before any repair')


if __name__ == '__main__':
    main()
