"""V2 closed-artifact audit of named telemetry records; no bot execution.

The unexecuted V1 reviewer assumed positional rows even though checks.py writes
named records. This version independently validates the complete record schema.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

COLUMNS = ('endpoint', 'pending', 'taggedPending', 'proposals', 'merges',
           'evictions', 'services', 'transferProposals', 'transferAdmitted',
           'transferRejected', 'transferMerged', 'taggedEvictions',
           'taggedServices', 'newTags')

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_pending_telemetry.patch import patch


def read(path):
    return json.loads(Path(path).read_text())


def validate_results(results, target):
    expected = [(s['id'], cap) for s in target['privateStreams']
                for cap in target['capacities']]
    reference = results['original']['cases']
    for mode in ('original', 'off', 'on'):
        result = results[mode]
        assert result['passed'] and result['mode'] == mode
        assert result['newGames'] == 0 and result['strengthEvidence'] is False
        assert [(c['stream'], c['capacity']) for c in result['cases']] == expected
        for case, other in zip(result['cases'], reference, strict=True):
            assert len(case['fingerprints']) == target['decisionsPerStream']
            assert case['fingerprints'] == other['fingerprints']
            if mode != 'on':
                assert case['telemetry'] == []

    counts = dict(transferProposals=0, transferRejected=0, taggedEvictions=0)
    observations = 0
    for case, (stream, cap) in zip(results['on']['cases'], expected, strict=True):
        spec = next(s for s in target['privateStreams'] if s['id'] == stream)
        private = read(ROOT/spec['path'])
        decision_indices = [i for i, e in enumerate(private['events']) if 'clock' in e]
        decision_indices = decision_indices[:target['decisionsPerStream']]
        assert [f['ply'] for f in case['fingerprints']] == decision_indices
        assert len(case['telemetry']) == decision_indices[-1]+1
        previous = None
        for endpoint, rows in enumerate(case['telemetry']):
            assert len(rows) == endpoint+1
            assert all(type(r) is dict and set(r) == set(COLUMNS) for r in rows)
            assert [r['endpoint'] for r in rows] == list(range(endpoint+1))
            for i, r in enumerate(rows):
                assert all(type(v) is int and v >= 0 for v in r.values())
                (_, pending, tagged, proposals, merged, evicted, serviced,
                 transfers, admitted, rejected, transfer_merged,
                 tagged_evicted, tagged_serviced, allocated_tags) = (r[k] for k in COLUMNS)
                # Independent flow conservation: insertions excluding merges,
                # minus removals, exactly reconstruct the live queue.
                assert pending == proposals-merged-evicted-serviced
                assert 0 <= tagged <= pending
                assert transfers == admitted+rejected
                assert transfer_merged <= min(admitted, merged)
                assert allocated_tags == tagged+tagged_evicted+tagged_serviced
                assert tagged_evicted <= evicted and tagged_serviced <= serviced
                if previous is not None and i < len(previous):
                    assert all(r[k] >= previous[i][k] for k in COLUMNS[3:])
            assert sum(r['pending'] for r in rows) <= cap
            previous = rows
            observations += 1
        for fingerprint in case['fingerprints']:
            rows = case['telemetry'][fingerprint['ply']]
            stats, schedule = fingerprint['stats'], fingerprint['scheduling']
            assert len(stats) == 8 and len(schedule) == 5
            assert stats[0] == schedule[3] == schedule[4] == sum(r['pending'] for r in rows)
            assert schedule[0] == sum(r['services'] for r in rows)
            assert schedule[2] == sum(r['evictions'] for r in rows)
            assert 0 <= stats[1] <= cap
            assert len(fingerprint['rootsSha256']) == 64
        last = case['telemetry'][-1]
        for key in counts:
            counts[key] += sum(r[key] for r in last)
    assert counts == results['on']['counts']
    return dict(casesPerArm=len(expected), observations=observations, counts=counts)


def corruption_controls(results, target):
    checks = []
    for name in ('mode', 'fingerprint', 'negative', 'missing-column', 'endpoint',
                 'transfer-partition', 'tag-balance', 'queue-flow',
                 'service-total', 'eviction-total', 'summary'):
        bad = deepcopy(results)
        case = bad['on']['cases'][0]
        row = case['telemetry'][-1][-1]
        if name == 'mode':
            bad['on']['mode'] = 'off'
        elif name == 'fingerprint':
            case['fingerprints'][0]['rootsSha256'] = '0'*64
        elif name == 'negative':
            row['proposals'] = -1
        elif name == 'missing-column':
            row.pop('newTags')
        elif name == 'endpoint':
            row['endpoint'] += 1
        elif name == 'transfer-partition':
            row['transferProposals'] += 1
        elif name == 'tag-balance':
            row['newTags'] += 1
        elif name == 'queue-flow':
            row['proposals'] += 1
        elif name in ('service-total', 'eviction-total'):
            # Alter all arms equally so cross-arm equality alone cannot catch it.
            column = 0 if name == 'service-total' else 2
            for arm in bad.values():
                arm['cases'][0]['fingerprints'][0]['scheduling'][column] += 1
        elif name == 'summary':
            bad['on']['counts']['transferProposals'] += 1
        try:
            validate_results(bad, target)
        except (AssertionError, IndexError, KeyError, ValueError):
            checks.append(name)
        else:
            raise AssertionError('Corruption accepted: '+name)
    assert len(checks) == 11
    return checks


def review(plan):
    target_path = ROOT/plan['targetProtocol']
    target = read(target_path)
    base = ROOT/target['output']
    state = read(ROOT/'results/local-jobs'/target['id']/'state.json')
    progress = read(base/'progress.json')
    assert state['status'] == progress['status'] == 'completed' and state['returncode'] == 0
    assert state['planSha256'] == sha(target_path) and progress['active'] is None
    assert read(base/'protocol.json') == target
    assert read(ROOT/target['requiresClosedReview'])['passed']
    assert [a['id'] for a in progress['attempts']] == ['toolchain', 'build', 'original', 'off', 'on']
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['error'] is None and 0 <= attempt['peakRssBytes'] < 6*1024**3
        limit = 30 if attempt['id'] == 'toolchain' else target['buildSeconds'] if attempt['id'] == 'build' else target['processSeconds']
        assert 0 <= attempt['seconds'] <= limit+2
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'):
            assert sha(base/'source-snapshot'/name) == digest, name
    manifest = read(base/'native-manifest.json')
    assert manifest['changedFiles'] == ['src/bounded.rs']
    assert manifest['diagnosticOnly'] and manifest['defaultChanged'] is False
    for group in ('nativeHashes', 'sources'):
        for name, digest in manifest[group].items():
            assert sha(ROOT/name) == digest, name
    build = ROOT/target['build']
    origin = ROOT/target['parentBuild']/'source/fow_rust'
    original_files = [origin/name for name in ('Cargo.toml', 'Cargo.lock', 'pyproject.toml')]
    original_files += [p for p in (origin/'src').rglob('*') if p.is_file()]
    for old in original_files:
        new = build/'crate'/old.relative_to(origin)
        expected = patch(old.read_text()).encode() if old.relative_to(origin).as_posix() == 'src/bounded.rs' else old.read_bytes()
        assert new.read_bytes() == expected, str(new)
    wheels = list((build/'wheels').glob('*.whl'))
    assert len(wheels) == 1 and sha(wheels[0]) == manifest['wheelSha256']
    results = {mode:read(base/mode/'result.json') for mode in ('original', 'off', 'on')}
    runtime = read(ROOT/target['manifest'])
    for mode, result in results.items():
        native_root = ROOT/(target['parentBuild'] if mode == 'original' else target['build'])/'native'
        assert Path(result['native']).resolve().is_relative_to(native_root.resolve())
        assert sha(result['native']) == result['nativeSha256']
        attempt = next(a for a in progress['attempts'] if a['id'] == mode)
        assert attempt['command'] == ['nice', '-n', '10', runtime['pythonPath'],
            str(ROOT/'benchmarks/misty_pending_telemetry/checks.py'),
            '--plan', str(target_path), '--mode', mode,
            '--output', str(base/mode/'result.json')]
    checked = validate_results(results, target)
    controls = corruption_controls(results, target)
    gate = read(base/'gate.json')
    assert gate['passed'] and gate['fixedWorkParity']
    assert gate['protocolSha256'] == sha(target_path) and gate['sourcePins'] == len(target['hashes'])
    assert gate['casesPerArm'] == checked['casesPerArm'] and gate['counts'] == checked['counts']
    assert gate['newGames'] == 0 and not gate['strengthEvidence'] and not gate['linuxValidated']
    inputs = [base/'progress.json', base/'gate.json', base/'native-manifest.json',
              *[base/mode/'result.json' for mode in results]]
    return dict(passed=True, **checked, corruptionControls=controls,
                inputHashes={str(p.relative_to(ROOT)):sha(p) for p in inputs},
                newGames=0, strengthEvidence=False, defaultChanged=False,
                next='Only separately registered full-history measurement is eligible; no retention policy selected.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    with locked_job(args.plan) as job:
        result = review(job.plan)
        result['protocolSha256'] = sha(args.plan)
        save(job.out/'gate.json', result)


if __name__ == '__main__':
    main()
