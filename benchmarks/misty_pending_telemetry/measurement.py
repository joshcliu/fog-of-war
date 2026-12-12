"""Full private-history queue census with identical work in both native arms.

This is an availability/retention diagnostic. It does not choose moves, simulate
alternate outcomes, or claim that its fixed work fits a normal game clock.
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


def fingerprint(enum, work):
    roots = enum.native.get_by_index(list(range(enum.native.size())))
    return dict(endpoint=enum.native.endpoint(), digest=enum.digest,
                stats=enum.native.stats(), scheduling=enum.native.scheduling_stats(),
                rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(),
                work=work)


def probe(plan, index, mode, output):
    parent = ROOT/plan['parentBuild']
    native_root = parent/'native' if mode == 'original' else ROOT/plan['instrumentedBuild']/'native'
    sys.path[:0] = [str(native_root), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator
    from benchmarks.misty_pending_telemetry.checks import audit_diagnostics

    assert Path(fow_rust.__file__).resolve().is_relative_to(native_root.resolve())
    spec = plan['privateStreams'][index]
    assert sha(ROOT/spec['path']) == spec['sha256']
    data = read(ROOT/spec['path'])
    assert set(data) == {'id', 'side', 'seed', 'increment', 'events', 'development'}
    side = data['side'] == 'white'
    enum = LedgerEnumerator(side, plan['seedStart']+index, capacity=plan['capacity'])
    if mode == 'on':
        enum.native.enable_retention_diagnostics()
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
        # Mirror wire delivery: append intermediate observations, and do no
        # enumeration until the next recorded decision. Never read future events.
        if 'clock' not in event:
            continue
        start = time.monotonic()
        work = calls = 0
        while work < plan['workPerDecision'] and not enum.native.finished():
            steps = min(4096, plan['workPerDecision']-work)
            done = enum.native.advance(1.0, steps)
            assert done == steps or enum.native.finished(), 'Wall cutoff contaminated fixed-work comparison'
            work += done
            calls += 1
        advance_seconds = time.monotonic()-start
        assert enum.native.audit_queue()
        fp = fingerprint(enum, work)
        diagnostics = []
        if mode == 'on':
            diagnostics = audit_diagnostics(enum.native.retention_diagnostics(), enum.native)
            for r in diagnostics:
                assert r['pending'] == r['proposals']-r['merges']-r['evictions']-r['services']
        turns.append(dict(ply=history.ply, recordedClock=event['clock'],
                          fingerprint=fp, nativeCalls=calls,
                          advanceSeconds=advance_seconds,
                          inspectionSeconds=time.monotonic()-start-advance_seconds,
                          diagnostics=diagnostics))
    assert len(turns) == sum('clock' in e for e in data['events']) == spec['decisions']
    save(output, dict(passed=True, mode=mode, stream=spec['id'],
                     inputSha256=spec['sha256'], seed=plan['seedStart']+index,
                     native=str(fow_rust.__file__), nativeWrapperSha256=sha(fow_rust.__file__),
                     turns=turns, newGames=0, strengthEvidence=False,
                     actualHiddenBoardsUsed=False))


def summarize(original, on):
    assert original['passed'] and on['passed']
    assert original['mode'] == 'original' and on['mode'] == 'on'
    assert original['stream'] == on['stream'] and original['seed'] == on['seed']
    assert len(original['turns']) == len(on['turns'])
    for a, b in zip(original['turns'], on['turns'], strict=True):
        assert a['ply'] == b['ply'] and a['recordedClock'] == b['recordedClock']
        assert a['fingerprint'] == b['fingerprint'] and a['nativeCalls'] == b['nativeCalls']
    turns = on['turns']
    last = turns[-1]['diagnostics']
    totals = {k:sum(r[k] for r in last) for k in last[0] if k != 'endpoint'}
    by_lag = []
    for turn in turns:
        endpoint = turn['fingerprint']['endpoint']
        # The backlog histogram is a current queue census. Cumulative evictions
        # retain their event endpoint, not a claim about age at eviction time.
        by_lag.append(dict(ply=turn['ply'], pendingByEventLag={
            str(endpoint-r['endpoint']):r['pending'] for r in turn['diagnostics'] if r['pending']},
            taggedPendingByEventLag={str(endpoint-r['endpoint']):r['taggedPending']
                                    for r in turn['diagnostics'] if r['taggedPending']}))
    empty = [t for t in turns if t['fingerprint']['stats'][1] == 0]
    return dict(stream=on['stream'], decisions=len(turns), fixedWorkParity=True,
                emptyDecisions=len(empty),
                finishedEmptyDecisions=sum(t['fingerprint']['stats'][3] for t in empty),
                unfinishedEmptyDecisions=sum(not t['fingerprint']['stats'][3] for t in empty),
                maximumCurrentWorlds=max(t['fingerprint']['stats'][1] for t in turns),
                firstTruncationPly=next((t['ply'] for t in turns if t['fingerprint']['stats'][4]), None),
                totals=totals, backlog=by_lag,
                nativeAdvanceSeconds={mode:sum(t['advanceSeconds'] for t in result['turns'])
                                      for mode, result in [('original', original), ('on', on)]})


def study(plan_path):
    plan = read(plan_path)
    for dependency in plan['prerequisites']:
        assert read(ROOT/dependency)['passed'], dependency
    with locked_job(plan_path) as job:
        build_manifest = ROOT/plan['buildManifest']
        manifest = read(build_manifest)
        assert manifest['diagnosticOnly'] and manifest['defaultChanged'] is False
        artifact_hashes = {**manifest['nativeHashes'], **manifest['sources'],
                           str(build_manifest.relative_to(ROOT)):sha(build_manifest)}
        save(job.out/'frozen-runtime.json', dict(artifactHashes=artifact_hashes,
             prerequisiteHashes={p:sha(ROOT/p) for p in plan['prerequisites']},
             protocolSha256=sha(plan_path)))
        summaries = []
        for index, spec in enumerate(plan['privateStreams']):
            results = {}
            for mode in ('original', 'on'):
                for name, digest in artifact_hashes.items():
                    assert sha(ROOT/name) == digest, name
                label = f'{index}-{mode}'
                folder = job.run(label, [job.runtime['pythonPath'], Path(__file__).resolve(),
                    '--plan', plan_path.resolve(), '--index', index, '--mode', mode,
                    '--output', job.out/label/'result.json'], plan['processSeconds'])
                results[mode] = read(folder/'result.json')
            summaries.append(summarize(results['original'], results['on']))
        for name, digest in artifact_hashes.items():
            assert sha(ROOT/name) == digest, name
        save(job.out/'measurement.json', dict(streams=summaries,
             limitation='Fixed private actions and fixed native work; no real turn-clock or playing-strength claim. Cumulative evictions are indexed by their event endpoint, not by age at eviction. No exact hidden-state retention claim.'))
        save(job.out/'gate.json', dict(passed=True, fixedWorkParity=True,
             streams=len(summaries), decisions=sum(s['decisions'] for s in summaries),
             protocolSha256=sha(plan_path), sourcePins=len(plan['hashes']),
             newGames=0, strengthEvidence=False, defaultChanged=False,
             retentionPolicySelected=False,
             next='Audit all paired traces, report negative or inactive outcomes, and only then preregister one bounded retention hypothesis if supported. No automatic games.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--index', type=int)
    parser.add_argument('--mode', choices=('original', 'on'))
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.index is None:
        assert args.mode is None and args.output is None
        study(args.plan)
    else:
        assert args.mode is not None and args.output is not None
        probe(read(args.plan), args.index, args.mode, args.output)
