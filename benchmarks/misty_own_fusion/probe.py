"""Replay sealed private streams with unchanged Idle Budget update deadlines.

No search or counterfactual game is run. Recorded own actions are forced. Full
boards and opponent actions are absent from the child process inputs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def read(path): return json.loads(Path(path).read_text())
def save(path, value): Path(path).write_text(json.dumps(value, indent=2)+'\n')
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(plan, arm, index, output, parity=False):
    candidate = arm != 'parent'
    if candidate:
        sys.path.insert(0, str(ROOT/plan['build']/'native'))
    import chess
    import fow_rust
    import fow_bounded as runtime
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_own_fusion.ledger import Enumerator
    expected = read(ROOT/plan['output']/'native-manifest.json')
    if candidate:
        for path, digest in expected['nativeHashes'].items(): assert sha(path) == digest
        assert Path(fow_rust.__file__).is_relative_to(ROOT/plan['build']/'native')
    else:
        manifest = read(ROOT/plan['manifest'])
        for path, digest in manifest['nativeModuleHashes'].items(): assert sha(path) == digest
        assert not Path(fow_rust.__file__).is_relative_to(ROOT/plan['build'])
    assert fow_rust.research_allocator() == 'system'
    assert fow_rust.BoundedBelief.scheduling_self_test() == (8, 4)
    capacity = 262144
    for invalid in (0, 262145):
        try: fow_rust.BoundedBelief([chess.STARTING_FEN], True, invalid, 1)
        except ValueError: pass
        else: raise AssertionError('Invalid capacity accepted')
    feature_path = ROOT/plan['output']/'private'/f'{index}.json'
    sealed = read(ROOT/plan['output']/'private-manifest.json')
    assert sha(feature_path) == sealed[str(index)]
    feature = read(feature_path)
    assert set(feature) == {'id', 'side', 'seed', 'increment', 'events', 'development'}
    side = feature['side'] == 'white'
    seed = plan['paritySeeds'][index] if parity else feature['seed']
    enum = Enumerator(side, seed, capacity=capacity, fuse_own=arm=='fused')
    history = PrivateHistory(side)
    pending = []; rows = []
    max_slice_overrun = 0.
    for event in feature['events']:
        assert not set(event)-{'observation', 'ownMove', 'clock'}
        pending.append(event)
        if 'clock' not in event: continue
        start = time.monotonic()
        allowance = runtime.budget(event['clock'], feature['increment'])
        for queued in pending:
            obs = history.accept(queued['observation'])
            if history.ply:
                if 'ownMove' in queued:
                    enum.update_own_move(chess.Move.from_uci(queued['ownMove']), obs)
                else: enum.update_opp_move(obs)
        pending.clear()
        if parity:
            # Full completion on the first few private observations only.
            enum.rescue_end = None
            while not enum.native.finished() and time.monotonic()<start+10.:
                enum.native.advance(1.,4096)
            slices = enum.advance(time.monotonic()+.001)
            assert enum.native.finished() and not enum.native.stats()[4]
        else:
            enum.rescue_end = start+allowance-min(.15, .10*allowance)-1.
            slices = enum.advance(start+min(1., .30*allowance))
        elapsed = time.monotonic()-start
        enum.rescue_end = None
        stats = enum.native.stats()
        if not parity: assert elapsed <= allowance+.1, (history.ply, elapsed, allowance)
        assert stats[0] <= capacity and stats[1] <= capacity
        assert enum.native.audit_queue()
        assert enum.native.batch_stats()[1] <= 32
        enum.validate(enum.snapshot)
        assert enum.snapshot.endpoint == len(enum.events) == history.ply
        max_slice_overrun = max(max_slice_overrun,
            max((s['seconds']-s['allowance'] for s in slices), default=0.))
        assert max_slice_overrun <= .05, max_slice_overrun
        # Integrity checks/sampling occur after the charged update. This is a
        # diagnostic, not free computation available to a playing policy.
        roots = enum.sample_root_fens(n=32, rng=random.Random(seed+history.ply))
        legal = sorted(m.uci() for m in history.legal_moves())
        for fen in roots:
            board = FowBoard(fen)
            assert board.turn == side and observation(board, side) == history.current
            assert sorted(m.uci() for m in fow_moves(board)) == legal
        rows.append(dict(ply=history.ply, stats=list(stats), current=enum.size,
            finished=stats[3], truncated=stats[4], scheduling=list(enum.native.scheduling_stats()),
            elapsed=elapsed, allowance=allowance, idle=enum.idle_report,
            digest=enum.digest, roots=roots, capacity=capacity,
            fusion=list(enum.native.fusion_stats()) if candidate else [0,0]))
        save(output/'rows.json', rows)
        if parity and len(rows) == 3: break
    assert rows
    if parity:
        fingerprint=[{k:r[k] for k in ('ply','current','finished','truncated','digest','roots')} for r in rows]
    else: fingerprint=None
    result=dict(passed=True, arm=arm, stream=feature['id'], development=feature['development'],
        turns=len(rows), unavailable=sum(r['current']==0 for r in rows),
        finishedEmpty=sum(r['current']==0 and r['finished'] for r in rows),
        maxPending=max(r['stats'][0] for r in rows), maxCurrent=max(r['current'] for r in rows),
        finalDrops=rows[-1]['scheduling'][2], updateSeconds=sum(r['elapsed'] for r in rows),
        maxSliceOverrun=max_slice_overrun, rowsSha256=sha(output/'rows.json'),
        privateSha256=sha(feature_path), seed=seed, fingerprint=fingerprint,
        fusedAttempts=rows[-1]['fusion'][0],fusedRejections=rows[-1]['fusion'][1],
        newGames=0, searchExecuted=False, strengthEvidence=False)
    save(output/'result.json', result)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--arm', choices=('parent','off','fused'), required=True)
    parser.add_argument('--index', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--parity', action='store_true')
    args=parser.parse_args()
    run(read(args.plan), args.arm, args.index, args.output, args.parity)
