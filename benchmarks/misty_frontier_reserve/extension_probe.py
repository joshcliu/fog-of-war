"""Post-hoc private-frontier existence diagnostic, not a candidate rerun.

Reconstruct the exact recorded prefix, then independently ask whether any of its
published boards can explain the next two private observations. Opponent moves
are generated hypothetically; the actual opponent move and true board are absent.
"""
import argparse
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


def probe(plan, mode, output):
    target = read(ROOT/plan['targetProtocol'])
    native = ROOT/(target['parentBuild'] if mode == 'original' else target['build'])/'native'
    parent = ROOT/target['parentBuild']
    sys.path[:0] = [str(native), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator

    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    spec = target['privateStreams'][plan['streamIndex']]
    data = read(ROOT/spec['path'])
    assert sha(ROOT/spec['path']) == spec['sha256']
    previous = read(ROOT/target['output']/mode/'result.json')['cases'][plan['streamIndex']]
    expected = {t['ply']:t for t in previous['turns']}
    assert next(t['ply'] for t in previous['turns'] if t['fingerprint']['stats'][1] == 0) == plan['emptyPly']
    side = data['side'] == 'white'
    enum = LedgerEnumerator(side, target['seedStart']+plan['streamIndex'], capacity=target['capacity'])
    if mode == 'on':
        enum.native.enable_frontier_reserve()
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
        fp = dict(endpoint=enum.native.endpoint(), digest=enum.digest, stats=list(enum.native.stats()),
            scheduling=list(enum.native.scheduling_stats()),
            rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(), work=work)
        assert fp == expected[history.ply]['fingerprint']
        checked += 1
    assert history.ply == plan['frontierPly'] and roots
    own_event, next_event = data['events'][plan['frontierPly']+1:plan['emptyPly']+1]
    assert set(own_event) == {'ownMove', 'observation'}
    assert set(next_event) == {'clock', 'observation'}
    own = chess.Move.from_uci(own_event['ownMove'])
    own_obs = history.accept(own_event['observation'])
    next_obs = history.accept(next_event['observation'])
    start = time.monotonic()
    counts = dict(rootsVisited=0, rootsCompleted=0, ownIllegal=0, ownObservationRejected=0,
                  ownObservationAccepted=0, opponentMovesExamined=0)
    witness = None
    timed_out = False
    for root in roots:
        if time.monotonic()-start >= plan['extensionSeconds']:
            timed_out = True
            break
        counts['rootsVisited'] += 1
        board = FowBoard(root)
        assert observation(board, side) == data['events'][plan['frontierPly']]['observation']
        if own not in fow_moves(board):
            counts['ownIllegal'] += 1
            counts['rootsCompleted'] += 1
            continue
        board.push(own)
        if observation(board, side) != own_event['observation']:
            counts['ownObservationRejected'] += 1
            counts['rootsCompleted'] += 1
            continue
        counts['ownObservationAccepted'] += 1
        after_own = board.fen(en_passant='fen')
        for hypothetical in fow_moves(board):
            if time.monotonic()-start >= plan['extensionSeconds']:
                timed_out = True
                break
            counts['opponentMovesExamined'] += 1
            board.push(hypothetical)
            if observation(board, side) == next_event['observation']:
                witness = dict(rootFen=root, ownMove=own.uci(), afterOwnFen=after_own,
                    hypotheticalOpponentMove=hypothetical.uci(), finalFen=board.fen(en_passant='fen'),
                    actualOpponentMoveUsed=False)
            board.pop()
            if witness is not None:
                break
        if timed_out or witness is not None:
            break
        counts['rootsCompleted'] += 1
    elapsed = time.monotonic()-start
    native_check = None
    if witness is not None:
        # A single private witness is enough to compare rule semantics without
        # involving the large pending queue or ranking-based truncation.
        small = LedgerEnumerator(side, target['seedStart'], initial_fens=[witness['rootFen']], capacity=262144)
        small.update_own_move(own, own_obs)
        small.update_opp_move(next_obs)
        work = 0
        while not small.native.finished() and work < 65536:
            done = small.native.advance(1., 4096)
            assert done == 4096 or small.native.finished()
            work += done
        assert small.native.finished() and not small.native.stats()[4]
        descendants = small.native.get_by_index(list(range(small.native.size())))
        def identity(fen):
            b = FowBoard(fen)
            return (b.board_fen(), b.turn, b.castling_rights, b.ep_square,
                    b.halfmove_clock, b.fullmove_number)
        native_check = dict(compatibleDescendants=len(descendants),
            witnessPreserved=any(identity(f) == identity(witness['finalFen']) for f in descendants),
            allPrivateCompatible=all(observation(FowBoard(f), side) == next_event['observation'] for f in descendants),
            finished=True, truncated=False)
    complete = counts['rootsCompleted'] == len(roots)
    conclusion = 'witness exists' if witness is not None else 'no extension in published support' if complete else 'inconclusive: inspection budget exhausted'
    save(output, dict(passed=True, mode=mode, stream=spec['id'], prefixDecisionsMatched=checked,
        frontierPly=plan['frontierPly'], emptyPly=plan['emptyPly'], rootCount=len(roots),
        rootHash=expected[plan['frontierPly']]['fingerprint']['rootsSha256'],
        counts=counts, complete=complete, timedOut=timed_out, seconds=elapsed,
        witness=witness, nativeSingleRootCheck=native_check, conclusion=conclusion,
        newGames=0, actualHiddenBoardsUsed=False, strengthEvidence=False,
        limitation='Move/observation compatibility only. No repetition ledger or additional game-continuation constraint; not a proof this hypothetical path occurred or would win.'))


def study(plan_path):
    with locked_job(plan_path) as job:
        target = read(ROOT/job.plan['targetProtocol'])
        target_gate = read(ROOT/target['output']/'gate.json')
        target_state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
        assert target_state['status'] == 'completed' and target_state['returncode'] == 0
        assert target_gate['defaultOffParity'] and not target_gate['passed']
        result = {}
        for mode in ('original', 'on'):
            folder = job.run(mode, [job.runtime['pythonPath'], Path(__file__).resolve(),
                '--plan', plan_path.resolve(), '--mode', mode,
                '--output', job.out/mode/'result.json'], job.plan['processSeconds'])
            result[mode] = read(folder/'result.json')
        agreement = all(v['nativeSingleRootCheck'] is None or
            (v['nativeSingleRootCheck']['witnessPreserved'] and
             v['nativeSingleRootCheck']['allPrivateCompatible']) for v in result.values())
        save(job.out/'gate.json', dict(passed=agreement, diagnosticComplete=True,
            nativeRuleAgreement=agreement,
            protocolSha256=sha(plan_path), outcomes={k:v['conclusion'] for k,v in result.items()},
            newGames=0, strengthEvidence=False, candidateAdvanced=False,
            next='Interpret both fixed queries, including incomplete searches. This cannot reopen the failed reserve usefulness gate or admit games.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=('original', 'on'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.mode:
        probe(read(args.plan), args.mode, args.output)
    else:
        study(args.plan)
