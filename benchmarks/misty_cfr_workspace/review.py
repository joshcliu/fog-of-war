"""Passive terminal audit of the isolated CFR workspace diagnostic."""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert not args.output.exists()
    plan = read(args.plan)
    out = ROOT / plan['output']
    for path, digest in plan['hashes'].items():
        assert sha(ROOT / path) == digest, path
    job = read(ROOT / 'results/local-jobs' / plan['id'] / 'state.json')
    assert job['status'] == 'completed' and job['returncode'] == 0
    assert job['planSha256'] == sha(args.plan)
    assert job['runnerSha256'] == sha(ROOT / plan['runner'])
    assert plan['registeredAt'] < job['startedAt'] < job['finishedAt']
    progress = read(out / 'progress.json')
    expected = ['prepare', 'build', 'parent-parity', 'candidate-old-method-parity',
                'exact-and-oracle', 'fixed-work-throughput']
    assert progress['status'] == 'completed' and progress['active'] is None
    assert [a['id'] for a in progress['attempts']] == expected
    assert all(a['status'] == 'completed' and a['returncode'] == 0
               and a['error'] is None and a['peakRssBytes'] < 6 * 2**30
               for a in progress['attempts'])
    log = (ROOT / 'results/local-jobs' / plan['id'] / 'run.log').read_text()
    assert f'Acquired compute slot: {plan["id"]}' in log
    assert f'Released compute slot: {plan["id"]}' in log
    manifest = read(out / 'candidate-manifest.json')
    assert manifest['protocolSha256'] == sha(args.plan)
    for path, digest in manifest['hashes'].items():
        assert sha(path) == digest, path
    target = ROOT / plan['build']
    parent = ROOT / plan['source']
    changed = []
    for path in (target / 'source').rglob('*'):
        if path.is_file() and '__pycache__' not in path.parts:
            relative = path.relative_to(target / 'source')
            if path.read_bytes() != (parent / relative).read_bytes():
                changed.append(str(relative))
    assert changed == ['fow_rust/src/lib.rs']
    # Independently remove the two added blocks; every old native byte remains.
    source = (target / 'source/fow_rust/src/lib.rs').read_text()
    start = source.index('fn eq_traverse_reach_workspace(')
    stop = source.index('/// Read-only value of a node under the CURRENT strategy', start)
    source = source[:start - 1] + source[stop:]
    doc = '    /// Opt-in fixed-profile full-width pass, with opponent path reach and\n'
    method = source.index('    fn equilibrium_pass_reach_workspace_weighted(')
    start = source.rfind(doc, 0, method)
    assert start >= 0
    end = source.index('\n        Ok(())\n    }\n', method) + len('\n        Ok(())\n    }\n')
    source = source[:start - 1] + source[end:]
    assert source == (parent / 'fow_rust/src/lib.rs').read_text()
    gate = read(out / 'gate.json')
    for path, digest in gate['results'].items():
        assert sha(out / path) == digest, path
    before = read(out / 'parent-parity/result.json')
    off = read(out / 'candidate-old-method-parity/result.json')
    assert before == off and before['passed']
    for label in expected[2:]:
        identity = read(out / label / 'native-identity.json')
        native = (ROOT / plan['parentNative'] if label == 'parent-parity'
                  else target / 'native').resolve()
        assert any(p.endswith('.so') for p in identity['modules'])
        for path, digest in identity['modules'].items():
            assert Path(path).is_relative_to(native) and sha(path) == digest
            assert digest == (plan['hashes'][str(Path(path).relative_to(ROOT))]
                              if label == 'parent-parity' else manifest['hashes'][path])
    exact = read(out / 'exact-and-oracle/result.json')
    assert exact['passed'] and len(exact['bitExact']) == 8
    assert len(exact['growthAndSharedNodes']) == 4
    assert all(r['passes'] == 100 for r in exact['bitExact'] + exact['growthAndSharedNodes'])
    oracle = exact['independent']
    assert oracle['passed'] and len(oracle['cases']) == 36 and oracle['passes'] == 216
    assert oracle['transactionalRejections'] == 6
    assert max(c['maxError'] for c in oracle['cases']) < 1e-12
    assert exact['analytic']['passed'] and len(exact['kuhn']) == 4
    assert all(c['passed'] and all(c['checks'].values()) for c in exact['kuhn'])
    timing = read(out / 'fixed-work-throughput/result.json')
    assert len(timing['cases']) == len(plan['timing']['cases'])
    ratios = []
    for i, (case, spec) in enumerate(zip(timing['cases'], plan['timing']['cases'])):
        assert all(case[k] == value for k, value in spec.items())
        assert case['seed'] == plan['timingSeed'] + i
        assert len(case['trials']) == plan['timing']['trials']
        case_ratios = []
        for j, trial in enumerate(case['trials']):
            assert trial['index'] == j
            assert trial['first'] == ('workspace' if (i + j) % 2 else 'old')
            assert all(v > 0 for v in trial['seconds'].values())
            ratio = trial['seconds']['old'] / trial['seconds']['workspace']
            assert ratio == trial['speedup']
            case_ratios.append(ratio)
        assert statistics.median(case_ratios) == case['medianSpeedup']
        ratios.extend(case_ratios)
    speedup = math.exp(statistics.mean(map(math.log, ratios)))
    assert speedup == timing['geometricSpeedup'] == gate['geometricSpeedup']
    useful = (speedup >= plan['timing']['minimumGeometricSpeedup']
              and timing['paired95Interval'][0] > 1
              and min(c['medianSpeedup'] for c in timing['cases']) >= plan['timing']['minimumCaseMedian'])
    assert useful == timing['useful'] == gate['useful'] == gate['passed']
    assert gate['correct'] and gate['defaultOffParity']
    assert not any(gate[k] for k in ['newGames', 'controllerIntegrated', 'linuxValidated',
                                   'strengthEvidence', 'defaultChanged'])
    result = dict(passed=True, checkedAt=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  planSha256=sha(args.plan), reviewerSha256=sha(__file__),
                  sourcePinsVerified=len(plan['hashes']), generatedPinsVerified=len(manifest['hashes']),
                  oldSourcePreserved=True, nativeIdentityVerified=True,
                  exactStatisticPasses=1200, terminalOraclePasses=216, kuhnRuns=4,
                  pairedTimingBlocks=len(ratios), geometricSpeedup=speedup,
                  gatePassed=useful, engineCalls=0, strengthEvidence=False,
                  limitations='Passive terminal review; tiny synthetic timing blocks do not predict full-search or Linux speedup.')
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
