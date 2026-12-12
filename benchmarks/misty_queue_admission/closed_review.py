"""Independent engine-free accounting for the closed Linux kernel study."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def review(plan_path):
    plan = read(plan_path); out = ROOT/plan['output']; progress = read(out/'progress.json')
    assert progress['status'] == 'completed; engineering diagnostic only'
    assert read(out/'protocol.json') == plan
    for path, digest in plan['hashes'].items(): assert sha(ROOT/path) == digest, path
    labels = ['build','contracts','parity-original','parity-off','parity-on',
              'kernel-mixed','kernel-unfilled','kernel-reject']
    assert [a['label'] for a in progress['attempts']] == labels
    for attempt in progress['attempts']:
        label = attempt['label']; execution = read(out/label/'execution.json')
        assert attempt['status'] == 'completed' and execution['returncode'] == 0
        assert execution['peakProcessTreeRssBytes'] < 6*1024**3
        for key in ('returncode','elapsedSeconds','peakProcessTreeRssBytes'):
            assert attempt[key] == execution[key]
        command = read(out/label/'command.json')
        assert command['cpuLane'] == plan['resources']['cpuAffinity']
        if label != 'build':
            assert '--plan' in command['command']
            assert command['command'][command['command'].index('--plan')+1].endswith(str(plan_path))
    native = read(out/'native-manifest.json')
    assert native['changedFiles'] == ['src/bounded.rs'] and native['defaultEnabled'] is False
    assert native['diagnosticOnly'] and native['hashes']
    contracts = read(out/'contracts/result.json')
    assert contracts['passed'] and contracts['completeQueueComparisons'] > 20000
    assert contracts['skippedAdmissions'] > 0 and contracts['defaultOff']
    reports = {mode:read(out/f'parity-{mode}/result.json') for mode in ('original','off','on')}
    normalized = {}; pending = {}; skips = 0
    expected_cases = [(s, c) for s in plan['parityCases'] for c in plan['parityCapacities']]
    decisions = {}
    for mode, report in reports.items():
        assert report['passed'] and report['mode'] == mode and report['privateInputsOnly']
        assert report['newGames'] == 0 and not report['strengthEvidence']
        assert len(report['cases']) == len(expected_cases)
        normalized[mode] = []; pending[mode] = []; decisions[mode] = 0
        for case, (spec, capacity) in zip(report['cases'], expected_cases, strict=True):
            assert case['id'] == spec['id'] and case['capacity'] == capacity and case['seed'] == spec['seed']
            feature = read(ROOT/spec['path']); side = feature['color'] == 'white'
            expected_plies = [i for i in range(len(feature['observations'])) if (i%2 == 0) == side][:plan['parityDecisions']]
            assert [r['fingerprint']['ply'] for r in case['rows']] == expected_plies
            assert len(case['rows']) == plan['parityDecisions']
            for row in case['rows']:
                f = row['fingerprint']; assert 0 <= f['work'] <= plan['parityWorkPerDecision']
                assert f['work'] == plan['parityWorkPerDecision'] or f['stats'][3]
                if mode == 'off': assert row['skippedAdmissions'] == 0
            normalized[mode].append([r['fingerprint'] for r in case['rows']])
            decisions[mode] += len(case['rows'])
            if mode != 'original':
                pending[mode].append([r['pendingFingerprint'] for r in case['rows']])
            if mode == 'on': skips += case['rows'][-1]['skippedAdmissions']
    assert normalized['original'] == normalized['off'] == normalized['on']
    assert pending['off'] == pending['on'] and skips > 0
    preflight = read(out/'preflight.json')
    assert preflight['passed'] and preflight['skippedAdmissions'] == skips
    assert preflight['privateDecisionsPerArm'] == decisions['on']
    ratios = {}; times = {}
    kernel = plan['kernel']
    for profile in kernel['profiles']:
        r = read(out/f'kernel-{profile}/result.json')
        raw = [json.loads(s) for s in (out/f'kernel-{profile}/calls.jsonl').read_text().splitlines()]
        assert r['passed'] and r['kernelOnly'] and r['profile'] == profile and r['calls'] == raw
        assert r['newGames'] == 0 and not r['strengthEvidence']
        expected = [(seed, i, enabled) for seed in kernel['seeds']
                    for i, enabled in enumerate((False,True,True,False))]
        assert [(c['seed'],c['order'],c['enabled']) for c in raw] == expected
        for row in raw:
            assert math.isfinite(row['seconds']) and 0 < row['seconds'] <= row['wholeCallSeconds']
            assert 0 <= row['skippedAdmissions'] <= row['drops']
            assert (row['skippedAdmissions'] == 0) == (not row['enabled'] or profile == 'unfilled')
        signature = lambda c: tuple(c[k] for k in ('drops','fingerprint','services','size','tickets'))
        for start in range(0,len(raw),4):
            assert all(signature(c) == signature(raw[start]) for c in raw[start:start+4])
        old = sum(c['seconds'] for c in raw if not c['enabled'])
        new = sum(c['seconds'] for c in raw if c['enabled'])
        assert r['originalSeconds'] == old and r['optimizedSeconds'] == new and r['ratio'] == new/old
        ratios[profile] = new/old; times[profile] = dict(original=old, optimized=new)
    mixed = ratios['mixed'] <= kernel['mixedMaximumRatio']
    unfilled = times['unfilled']['optimized'] <= times['unfilled']['original']*kernel['unfilledMaximumRatio']+kernel['unfilledAbsoluteToleranceSeconds']
    reject = ratios['reject'] < 1.
    passed = mixed and unfilled and reject; gate = read(out/'gate.json')
    assert gate['passed'] and gate['engineeringGatePassed'] == passed == progress['engineeringGatePassed']
    assert gate['kernelRatios'] == ratios and gate['skippedAdmissions'] == skips
    assert not gate['automaticGameLaunch'] and not gate['strengthEvidence'] and not gate['defaultChanged']
    return dict(passed=True, pins=len(plan['hashes']), processes=len(labels),
        privateDecisions=decisions, skippedAdmissions=skips, kernelRatios=ratios,
        engineeringGatePassed=passed, newGames=0, strengthEvidence=False, defaultChanged=False,
        scope='Local engine-free verification of complete fetched artifacts, immutable input pins and independent gate arithmetic. The remote worker verified Linux native/source hashes and native complete-structure invariants; no local native runtime was loaded.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True); a = p.parse_args()
    result = review(a.plan)
    with a.output.open('x') as f: f.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
