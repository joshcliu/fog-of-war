"""Describe the private fact that rejects a closed, reproducible root pool.

This is a diagnostic over a previously recorded prefix, not a sampler change or
another seed trial. No actual opponent actions or hidden referee boards enter.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def census(plan, output):
    target = read(ROOT/plan['targetProtocol'])
    parent = ROOT/target['parentBuild']
    native = parent/'native'
    sys.path[:0] = [str(native), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator

    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    spec = target['privateStreams'][plan['streamIndex']]
    assert sha(ROOT/spec['path']) == spec['sha256']
    data = read(ROOT/spec['path'])
    prior = read(ROOT/target['output']/'original/result.json')['cases'][plan['streamIndex']]
    expected = {t['ply']: t['fingerprint'] for t in prior['turns']}
    side = data['side'] == 'white'
    enum = LedgerEnumerator(side, target['seedStart']+plan['streamIndex'], capacity=target['capacity'])
    history = PrivateHistory(side)
    checked = 0
    for event in data['events'][:plan['frontierPly']+1]:
        obs = history.accept(event['observation'])
        if history.ply:
            if 'ownMove' in event:
                enum.update_own_move(chess.Move.from_uci(event['ownMove']), obs)
            else:
                enum.update_opp_move(obs)
        if 'clock' not in event:
            continue
        work = 0
        while work < target['workPerDecision'] and not enum.native.finished():
            steps = min(4096, target['workPerDecision']-work)
            done = enum.native.advance(1., steps)
            assert done == steps or enum.native.finished()
            work += done
        roots = enum.native.get_by_index(list(range(enum.native.size())))
        fingerprint = dict(endpoint=enum.native.endpoint(), digest=enum.digest,
            stats=list(enum.native.stats()), scheduling=list(enum.native.scheduling_stats()),
            rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(), work=work)
        assert fingerprint == expected[history.ply]
        checked += 1
    assert history.ply == plan['frontierPly'] and roots
    own_event = data['events'][plan['frontierPly']+1]
    assert set(own_event) == {'ownMove', 'observation'}
    own = chess.Move.from_uci(own_event['ownMove'])
    observed = own_event['observation']
    old = data['events'][plan['frontierPly']]['observation']
    signatures, differences, occupants = Counter(), Counter(), Counter()
    representatives = {}
    visited = matched = illegal = 0
    start = time.monotonic()
    for root in roots:
        if time.monotonic()-start >= plan['censusSeconds']:
            break
        board = FowBoard(root)
        assert observation(board, side) == old
        visited += 1
        if own not in fow_moves(board):
            illegal += 1
            continue
        board.push(own)
        predicted = observation(board, side)
        diff = tuple((chess.square_name(sq), predicted[sq], observed[sq])
            for sq in range(64) if predicted[sq] != observed[sq])
        matched += not diff
        signatures[diff] += 1
        for sq, predicted_char, received_char in diff:
            differences[(sq, predicted_char, received_char)] += 1
            piece = board.piece_at(chess.parse_square(sq))
            occupants[(sq, piece.symbol() if piece else '-')] += 1
        # Representatives describe hypothetical retained roots, never truth.
        if diff not in representatives and len(representatives) < plan['maxExamples']:
            representatives[diff] = dict(hypotheticalRootFen=root,
                hypotheticalAfterOwnFen=board.fen(en_passant='fen'),
                predictedObservation=predicted)
    elapsed = time.monotonic()-start
    complete = visited == len(roots)
    assert sum(signatures.values())+illegal == visited
    save(output, dict(passed=True, complete=complete, roots=len(roots), visited=visited,
        matched=matched, illegal=illegal, seconds=elapsed, prefixDecisionsMatched=checked,
        rootHash=expected[plan['frontierPly']]['rootsSha256'], ownMove=own.uci(),
        privateObservationChanges=[dict(square=chess.square_name(s), before=a, after=b)
            for s, (a, b) in enumerate(zip(old, observed)) if a != b],
        mismatchSignatures=[dict(differences=list(k), count=v, example=representatives.get(k))
            for k, v in signatures.most_common()],
        mismatchCounts=[dict(square=k[0], predicted=k[1], observed=k[2], count=v)
            for k, v in differences.most_common()],
        hypotheticalOccupantsAtMismatchedSquares=[dict(square=k[0], occupant=k[1], count=v)
            for k, v in occupants.most_common()],
        newGames=0, actualHiddenBoardsUsed=False, strengthEvidence=False,
        limitation='Selected reused history. A mismatch census identifies missing retained support, not where the true trajectory was removed or a winning move.'))


def study(plan_path):
    with locked_job(plan_path) as job:
        prior = read(ROOT/job.plan['extensionOutput']/'gate.json')
        assert prior['passed'] and not prior['candidateAdvanced']
        state = read(ROOT/'results/local-jobs'/job.plan['extensionId']/'state.json')
        assert state['status'] == 'completed' and state['returncode'] == 0
        folder = job.run('census', [job.runtime['pythonPath'], __file__, '--plan',
            plan_path.resolve(), '--output', job.out/'census/result.json'], job.plan['processSeconds'])
        result = read(folder/'result.json')
        previous = read(ROOT/job.plan['extensionOutput']/'original/result.json')
        assert result['roots'] == previous['rootCount'] and result['rootHash'] == previous['rootHash']
        if result['complete']:
            assert result['matched'] == previous['counts']['ownObservationAccepted']
            assert result['illegal'] == previous['counts']['ownIllegal']
        save(job.out/'gate.json', dict(passed=True, complete=result['complete'],
            prefixReproduction=True, candidateAdvanced=False, newGames=0,
            strengthEvidence=False, protocolSha256=sha(plan_path)))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    if args.output:
        census(read(args.plan), args.output)
    else:
        study(args.plan)
