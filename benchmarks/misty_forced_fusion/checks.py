"""Forced own-event fusion private-history diagnostic; no move selection."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(plan, mode, output):
    parent = ROOT/plan['parentBuild']
    native = parent/'native' if mode == 'original' else ROOT/plan['build']/'native'
    sys.path[:0] = [str(native), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator

    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    assert fow_rust.BoundedBelief.scheduling_self_test() == (8, 4)
    contract_result = dict(passed=True, scope='original frozen module')
    if mode != 'original':
        from benchmarks.misty_forced_fusion.contracts import contracts
        contract_result = contracts(fow_rust, plan['seedStart']+100)
    results = []
    cases = [(index, plan['capacity'], None, plan['workPerDecision'])
             for index in range(len(plan['privateStreams']))]
    # Tiny queue cases exercise truncation and default-off equality early.
    cases += [(index, cap, 12, 4096) for index in range(2) for cap in (4, 64)]
    for index, capacity, limit, work_limit in cases:
        spec = plan['privateStreams'][index]
        assert sha(ROOT/spec['path']) == spec['sha256']
        data = json.loads((ROOT/spec['path']).read_text())
        assert set(data) == {'id', 'side', 'seed', 'increment', 'events', 'development'}
        side = data['side'] == 'white'
        enum = LedgerEnumerator(side, plan['seedStart']+index, capacity=capacity)
        if mode == 'on':
            enum.native.enable_forced_fusion()
            try:
                enum.native.enable_forced_fusion()
            except ValueError:
                pass
            else:
                raise AssertionError('Duplicate enable accepted')
        history = PrivateHistory(side)
        turns = []
        for event in data['events']:
            assert not set(event)-{'observation', 'ownMove', 'clock'}
            obs = history.accept(event['observation'])
            if history.ply:
                if 'ownMove' in event:
                    enum.update_own_move(chess.Move.from_uci(event['ownMove']), obs)
                else:
                    enum.update_opp_move(obs)
            if 'clock' not in event:
                continue
            start = time.monotonic()
            work = calls = 0
            while work < work_limit and not enum.native.finished():
                steps = min(4096, work_limit-work)
                done = enum.native.advance(1., steps)
                assert done == steps or enum.native.finished(), 'Deadline contaminated fixed work'
                work += done
                calls += 1
            elapsed = time.monotonic()-start
            assert enum.native.audit_queue()
            roots = enum.native.get_by_index(list(range(enum.native.size())))
            count = min(len(roots), plan['privateSamplesPerTurn'])
            indices = sorted({j*(len(roots)-1)//max(1, count-1) for j in range(count)})
            for i in indices:
                board = FowBoard(roots[i])
                assert board.turn == side and observation(board, side) == history.current
            fusion = enum.native.forced_fusion_stats() if mode != 'original' else (False, 0, 0, 0, 0)
            if mode == 'off':
                assert fusion == (False, 0, 0, 0, 0)
            if mode == 'on':
                assert fusion[0] and fusion[1] == fusion[2]+fusion[3]
            turns.append(dict(ply=history.ply, recordedClock=event['clock'],
                fingerprint=dict(endpoint=enum.native.endpoint(), digest=enum.digest,
                    stats=enum.native.stats(), scheduling=enum.native.scheduling_stats(),
                    rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(), work=work),
                nativeCalls=calls, advanceSeconds=elapsed,
                inspectionSeconds=time.monotonic()-start-elapsed,
                privateBoardsChecked=len(indices), fusion=fusion))
            if limit is not None and len(turns) == limit:
                break
        assert len(turns) == (spec['decisions'] if limit is None else limit)
        if mode != 'original':
            try:
                enum.native.enable_forced_fusion()
            except ValueError:
                pass
            else:
                raise AssertionError('Late enable accepted')
        results.append(dict(stream=spec['id'], index=index, capacity=capacity,
            completeHistory=limit is None, seed=plan['seedStart']+index,
            inputSha256=spec['sha256'], turns=turns))
    output.write_text(json.dumps(dict(passed=True, mode=mode, native=str(fow_rust.__file__),
        cases=results, contracts=contract_result, newGames=0, actualHiddenBoardsUsed=False, strengthEvidence=False), indent=2)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--mode', choices=('original', 'off', 'on'), required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    run(json.loads(args.plan.read_text()), args.mode, args.output)
