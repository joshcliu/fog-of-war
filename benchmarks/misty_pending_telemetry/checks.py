"""Fixed-work instrumentation parity. Only sealed private streams are loaded."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

COLUMNS = ('endpoint', 'pending', 'taggedPending', 'proposals', 'merges',
           'evictions', 'services', 'transferProposals', 'transferAdmitted',
           'transferRejected', 'transferMerged', 'taggedEvictions',
           'taggedServices', 'newTags')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def audit_diagnostics(rows, native):
    assert all(len(row) == len(COLUMNS) for row in rows)
    records = [dict(zip(COLUMNS, row, strict=True)) for row in rows]
    assert [r['endpoint'] for r in records] == list(range(native.endpoint()+1))
    for r in records:
        assert all(isinstance(x, int) and x >= 0 for x in r.values())
        assert r['taggedPending'] <= r['pending']
        assert r['transferAdmitted'] + r['transferRejected'] == r['transferProposals']
        assert r['newTags'] == r['taggedPending'] + r['taggedEvictions'] + r['taggedServices']
        assert r['transferMerged'] <= r['transferAdmitted']
        assert r['taggedEvictions'] <= r['evictions']
        assert r['taggedServices'] <= r['services']
        assert r['merges'] <= r['proposals']
    assert sum(r['pending'] for r in records) == native.stats()[0]
    services, _, drops, _, _ = native.scheduling_stats()
    assert sum(r['services'] for r in records) == services
    assert sum(r['evictions'] for r in records) == drops
    return records


def run(plan, mode, out):
    build = ROOT/plan['parentBuild']
    native_root = build/'native' if mode == 'original' else ROOT/plan['build']/'native'
    sys.path[:0] = [str(native_root), str(build/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator
    assert Path(fow_rust.__file__).resolve().is_relative_to(native_root.resolve())
    assert fow_rust.research_allocator() == 'system'
    assert fow_rust.BoundedBelief.scheduling_self_test() == (8, 4)
    if mode != 'original':
        assert fow_rust.BoundedBelief.retention_diagnostics_self_test() == (1, 1, 1)
    cases, counts = [], dict(transferProposals=0, transferRejected=0, taggedEvictions=0)
    for index, spec in enumerate(plan['privateStreams']):
        path = ROOT/spec['path']
        assert sha(path) == spec['sha256']
        data = json.loads(path.read_text())
        assert set(data) == {'id', 'side', 'seed', 'increment', 'events', 'development'}
        side = data['side'] == 'white'
        for capacity in plan['capacities']:
            enum = LedgerEnumerator(side, plan['seedStart']+index, capacity=capacity)
            if mode == 'on':
                enum.native.enable_retention_diagnostics()
                try:
                    enum.native.enable_retention_diagnostics()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Repeated enable accepted')
            history = PrivateHistory(side)
            fingerprints, telemetry = [], []
            decisions = 0
            for event in data['events']:
                assert not set(event)-{'observation', 'ownMove', 'clock'}
                obs = history.accept(event['observation'])
                if history.ply:
                    if 'ownMove' in event:
                        enum.update_own_move(chess.Move.from_uci(event['ownMove']), obs)
                    else:
                        enum.update_opp_move(obs)
                # One operation per intermediate observation forces unfinished
                # transfer and FIFO cases without rewriting observation order.
                steps = plan['decisionWorkSteps'] if 'clock' in event else 1
                done = enum.native.advance(1., steps)
                assert done == steps or enum.native.finished(), 'Timing affected fixed-work parity'
                assert enum.native.audit_queue()
                if mode == 'on':
                    telemetry.append(audit_diagnostics(enum.native.retention_diagnostics(), enum.native))
                elif mode == 'off':
                    assert enum.native.retention_diagnostics() == []
                if 'clock' not in event:
                    continue
                size = enum.native.size()
                roots = enum.native.get_by_index(list(range(size)))
                fingerprint = dict(ply=history.ply, stats=enum.native.stats(),
                    scheduling=enum.native.scheduling_stats(), digest=enum.digest,
                    rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(),
                    work=done)
                fingerprints.append(fingerprint)
                decisions += 1
                if decisions >= plan['decisionsPerStream']:
                    break
            assert decisions == plan['decisionsPerStream']
            if mode != 'original':
                try:
                    enum.native.enable_retention_diagnostics()
                except ValueError:
                    pass
                else:
                    raise AssertionError('Late enable accepted')
            if mode == 'on':
                for key in counts:
                    counts[key] += sum(r[key] for r in telemetry[-1])
            cases.append(dict(stream=spec['id'], capacity=capacity,
                              fingerprints=fingerprints, telemetry=telemetry))
    result = dict(passed=True, mode=mode, native=str(fow_rust.__file__),
                  nativeSha256=sha(fow_rust.__file__), cases=cases, counts=counts,
                  newGames=0, strengthEvidence=False)
    out.write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--mode', choices=('original', 'off', 'on'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    run(json.loads(args.plan.read_text()), args.mode, args.output)
