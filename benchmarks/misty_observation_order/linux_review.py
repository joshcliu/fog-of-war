"""Passive Linux qualification audit, including failed usefulness gates."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def digest(data): return hashlib.sha256(data).hexdigest()


def native_summary(plan, result):
    assert result['passed'] and len(result['cases']) == len(plan['timing']['cases'])
    logs = []
    for i, (case, spec) in enumerate(zip(result['cases'], plan['timing']['cases'], strict=True)):
        assert case['id'] == spec['id'] and len(case['trials']) == plan['timing']['trials']
        for n, t in enumerate(case['trials']):
            assert t['seed'] == plan['timingSeed']+i*100+n and t['workUnits'] > 0
            assert all(math.isfinite(t[k]) and t[k] > 0 for k in ('parentSeconds', 'candidateSeconds', 'speedup'))
            assert t['speedup'] == t['parentSeconds']/t['candidateSeconds']
            logs.append(math.log(t['speedup']))
        assert case['medianSpeedup'] == statistics.median(t['speedup'] for t in case['trials'])
    rng = random.Random(plan['bootstrapSeed']); samples = []
    for _ in range(plan['timing']['bootstrapReplicates']):
        means = [statistics.mean(rng.choices([math.log(t['speedup']) for t in c['trials']], k=len(c['trials']))) for c in result['cases']]
        samples.append(math.exp(statistics.mean(means)))
    samples.sort(); interval = [samples[int(.025*len(samples))], samples[int(.975*len(samples))]]
    speed = math.exp(statistics.mean(logs))
    passed = (speed >= plan['timing']['minimumGeometricSpeedup'] and interval[0] > 1
        and all(c['medianSpeedup'] >= plan['timing']['minimumCaseMedian'] for c in result['cases']))
    assert speed == result['geometricSpeedup'] and interval == result['paired95Interval']
    assert passed == result['useful']
    return dict(passed=passed, geometricSpeedup=speed, paired95Interval=interval, trials=len(logs))


def controller_labels(plan):
    labels = [f'fixed-{i}-0-{m}' for i in range(len(plan['fixedCases'])) for m in ('parent', 'off', 'on')]
    labels += [f'fixed-{i}-0-{m}' for i in (0, 1) for m in ('one', 'checkpoint-cancel', 'root-cancel')]
    for i in range(len(plan['timedCases'])):
        for repeat in range(plan['timedRepeats']):
            labels += [f'timed-{i}-{repeat}-{m}' for m in (('off', 'on') if (i+repeat)%2 == 0 else ('on', 'off'))]
    return labels


def controller_summary(plan, rows):
    assert set(rows) == set(controller_labels(plan))
    for label, pair in rows.items():
        r, raw = pair
        assert r['passed'] and r['privateInputsOnly'] and not r['strengthEvidence'] and r['newGames'] == 0
        assert label == f"{r['kind']}-{r['index']}-{r['repeat']}-{r['mode']}"
        assert r['seed'] == plan['privateSeed']+r['index']+r['repeat']*100+(1000 if r['kind']=='timed' else 0)
        assert r['fingerprint']['move'] == raw['move'] and r['fingerprint']['source'] == raw['source']
        assert r['workUnits'] == sum(s['steps'] for s in raw['slices']) and r['beliefSeconds'] == raw['beliefSeconds']
        assert r['currentWorlds'] == raw['currentWorlds'] and r['emergency'] == (raw['source']=='emergency')
        assert raw['decisionSeconds'] <= raw['budgetSeconds']+.1 and raw['treeNodes'] <= 8192 and len(raw['roots']) <= 32
        assert raw['uci']['restarts'] == raw['uci']['hardKills'] == 0
        assert raw['error'] is None or raw['searchInterrupted']
        assert raw['digest'] == r['before']['digest'] and raw['endpoint'] == r['before']['endpoint']
    for i in range(len(plan['fixedCases'])):
        parent, off, on = [rows[f'fixed-{i}-0-{m}'][0] for m in ('parent', 'off', 'on')]
        assert parent['before'] == off['before'] == on['before']
        assert parent['fingerprint'] == off['fingerprint'] == on['fingerprint']
    for i in (0, 1):
        one = rows[f'fixed-{i}-0-one'][0]; cancel, raw = rows[f'fixed-{i}-0-checkpoint-cancel']
        for key in ('move', 'roots', 'iterations', 'treeNodes', 'policy', 'actionValues', 'rng', 'snapshot', 'risk'):
            assert one['fingerprint'][key] == cancel['fingerprint'][key]
        assert raw['searchInterrupted'] and raw['completedPolicyRetained'] and raw['iterations'] == 1
        raw = rows[f'fixed-{i}-0-root-cancel'][1]
        assert raw['source'] == 'emergency' and not raw['iterations'] and not raw['completedPolicyRetained']
    pairs = []
    for i in range(len(plan['timedCases'])):
        for repeat in range(plan['timedRepeats']):
            off, on = [rows[f'timed-{i}-{repeat}-{m}'][0] for m in ('off', 'on')]
            assert off['before'] == on['before']
            eligible = min(off['workUnits'], on['workUnits']) >= plan['minimumTimedWork']
            ratio = None
            if eligible:
                assert all(math.isfinite(r['beliefSeconds']) and r['beliefSeconds'] > 0 for r in (off, on))
                ratio = (on['workUnits']/on['beliefSeconds'])/(off['workUnits']/off['beliefSeconds'])
                assert math.isfinite(ratio) and ratio > 0
            pairs.append(dict(index=i, repeat=repeat, eligible=eligible, workRateRatio=ratio,
                offWork=off['workUnits'], onWork=on['workUnits'], offBeliefSeconds=off['beliefSeconds'], onBeliefSeconds=on['beliefSeconds'],
                offEmergency=off['emergency'], onEmergency=on['emergency'], offWorlds=off['currentWorlds'], onWorlds=on['currentWorlds']))
    eligible = [p for p in pairs if p['eligible']]
    speed = math.exp(statistics.mean(math.log(p['workRateRatio']) for p in eligible)) if eligible else None
    availability = all(not (p['offWorlds'] > 0 and p['onWorlds'] == 0) for p in pairs)
    passed = len(eligible) >= plan['minimumEligiblePairs'] and speed >= plan['minimumWorkRateSpeedup'] and availability
    return dict(timedPairs=pairs, eligiblePairs=len(eligible), geometricWorkRateSpeedup=speed,
                noAvailabilityRegression=availability, passed=passed)


def admission_review(plan, folder, native_passed):
    from benchmarks.host_admission import assess
    expected = ['build', 'native-correctness-and-throughput']
    if native_passed:
        expected += ['fixed-controller-and-deadlines']
        expected += [f'timed-pair-{i}-{r}' for i in range(len(plan['timedCases'])) for r in range(plan['timedRepeats'])]
    assert sorted(p.stem for p in folder.glob('*.jsonl')) == sorted(expected)
    total = 0.
    for label in expected:
        rows = [json.loads(s) for s in (folder/(label+'.jsonl')).read_text().splitlines()]
        consecutive = 0
        for row in rows:
            before, after = [dict(row[k], ticks={int(c): t for c, t in row[k]['ticks'].items()}) for k in ('before', 'after')]
            verdict = assess(before, after, plan['resources']['cpuAffinity'], 256, plan['hostAdmission'])
            for key in ('eligible', 'checks', 'load1', 'cpuPressure', 'memoryPressure'): assert verdict[key] == row[key]
            consecutive = consecutive+1 if verdict['eligible'] else 0
            assert consecutive == row['consecutive']
        assert rows and consecutive >= plan['hostAdmission']['consecutiveSamples']
        assert rows[-1]['elapsedSeconds'] <= plan['hostAdmission']['maximumWaitPerGateSeconds']+1
        total += rows[-1]['elapsedSeconds']
    assert total <= plan['hostAdmission']['maximumTotalWaitSeconds']+len(expected)
    return dict(groups=len(expected), measuredWaitSeconds=total, conditionsRecomputed=True)


def review(plan_path):
    plan = read(plan_path); out = ROOT/plan['output']; progress = read(out/'progress.json'); gate = read(out/'gate.json')
    assert read(out/'protocol.json') == plan and plan['status'] == 'registered'
    job = read(ROOT/'results/remote-jobs'/plan['id']/'state.json')
    assert job['status'] == 'completed' and job['exitCode'] == 0
    assert datetime.fromisoformat(plan['registeredAt']) < datetime.fromisoformat(job['startedAt']) < datetime.fromisoformat(job['completedAt'])
    assert job['cpuAffinity'] == plan['resources']['cpuAffinity'] and job['addressSpaceLimitGiB'] == 8
    previous = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert previous['status'] == 'completed' and previous['exitCode'] == 0
    assert datetime.fromisoformat(previous['completedAt']) <= datetime.fromisoformat(job['startedAt'])
    assert not progress['partial'] and progress['active'] is None
    assert gate['completed'] and gate['integrityPassed'] and not gate['newGames'] and not gate['defaultChanged']
    manifest = read(out/'candidate-manifest.json'); generated = manifest['hashes']
    for name, h in plan['hashes'].items(): assert sha(ROOT/name) == h, name
    before, after = [read(out/f'verified-inputs-{when}.json')['hashes'] for when in ('before', 'after')]
    assert before == plan['hashes'] and after == {**before, **generated}
    assert manifest['changedFiles'] == ['fow_rust/src/bounded.rs', 'fow_rust/src/lib.rs']
    assert not manifest['defaultChanged']
    # Verify extracted parent source/native hashes directly against the frozen
    # release ZIP. Rebuilt native bytes are verified by complete remote receipts.
    assert sha(ROOT/plan['parentArchive']) == plan['parentSha256']
    with zipfile.ZipFile(ROOT/plan['parentArchive']) as archive:
        parent = {}
        for info in archive.infolist():
            if info.is_dir(): continue
            for prefix, target in [('sources/misty/fow_rust/', 'source/fow_rust/'), ('correctness/source/src/', 'source/src/'), ('correctness/native/', 'native/')]:
                if info.filename.startswith(prefix):
                    rel = target+info.filename.removeprefix(prefix); data = archive.read(info)
                    parent[rel] = data
                    assert generated[plan['build']+'/parent/'+rel] == digest(data)
    for rel, data in parent.items():
        if not rel.startswith('source/') or '__pycache__' in rel: continue
        name = plan['build']+'/candidate/'+rel
        if rel.removeprefix('source/') in manifest['changedFiles']:
            captured = ROOT/manifest['sourceEvidence'][name]
            assert sha(captured) == generated[name] == generated[str(captured.relative_to(ROOT))]
        else: assert generated[name] == digest(data)
    old = parent['source/fow_rust/src/lib.rs'].decode()
    new = (out/'generated-source/fow_rust/src/lib.rs').read_text()
    begin = new.index('fn consistent_with_setup_cheap_first('); end = new.index('/// Hot-path observation-consistency check.', begin)
    assert new[:begin-1]+new[end:] == old
    added = new[begin:end].replace('fn consistent_with_setup_cheap_first(', 'fn consistent_with_setup(', 1)
    visibility = '    let visible = visible_squares_from_setup(next, perspective);\n    if visible != obs_visibility_mask {\n        return false;\n    }\n\n'
    assert added.count(visibility) == 1
    restored = added.replace(visibility+'    true\n}', '    true\n}', 1)
    body = restored.index(') -> bool {')+len(') -> bool {\n')
    restored = restored[:body]+visibility+restored[body:]
    assert restored == old[old.index('fn consistent_with_setup('):old.index('/// Hot-path observation-consistency check.', old.index('fn consistent_with_setup('))]
    native = native_summary(plan, read(out/'fixed-work-throughput/result.json'))
    assert native['passed'] == gate['nativeGatePassed']
    expected = ['build', 'parent-parity', 'candidate-default-off-parity', 'exact-and-oracle', 'fixed-work-throughput']
    if native['passed']: expected += controller_labels(plan)
    assert [a['label'] for a in progress['attempts']] == expected
    for a in progress['attempts']:
        label = a['label']; execution = read(out/label/'execution.json')
        assert a['status'] == 'completed' and a['returncode'] == 0
        assert all(a[k] == v for k, v in execution.items())
        assert execution['peakProcessTreeRssBytes'] < 6*2**30
        command = read(out/label/'command.json'); assert command['cpuLane'] == plan['resources']['cpuAffinity']
        if label != 'build':
            assert '--mode' in command['command'] and 'off' in command['command']
            identity = read(out/label/'identity.json')
            assert len(identity) == 4 and any(k.endswith('.so') for k in identity)
            route = plan['build']+('/parent/' if label == 'parent-parity' or label.endswith('-parent') else '/candidate/')
            assert all(k.startswith(route) and generated[k] == v for k, v in identity.items())
    assert read(out/'parent-parity/result.json') == read(out/'candidate-default-off-parity/result.json')
    assert read(out/'parent-parity/result.json')['cases'] == 276
    assert read(out/'exact-and-oracle/result.json') == dict(passed=True, cases=276, interruptedBoundaries=2924, officialSupportOracle=True)
    controller = None
    if native['passed']:
        assert gate['controllerExecuted']
        controller = controller_summary(plan, {label: (read(out/label/'result.json'), read(out/label/'decision.json')) for label in controller_labels(plan)})
        assert all(gate[k] == v for k, v in controller.items())
    else: assert not gate['controllerExecuted'] and not gate['passed']
    assert gate['passed'] == bool(native['passed'] and controller['passed'])
    admission = admission_review(plan, out/'host-admission', native['passed'])
    log = (ROOT/'results/remote-jobs'/plan['id']/'run.log').read_text()
    assert 'Acquired compute slot: '+plan['id'] in log and 'Released compute slot: '+plan['id'] in log
    return dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), protocolSha256=sha(plan_path),
        reviewerSha256=sha(__file__), processes=len(expected), inputPins=len(before), generatedPins=len(generated),
        native=native, controller=controller, hostAdmission=admission, gatePassed=gate['passed'], engineCalls=0, newGames=0, defaultChanged=False,
        provenance='Frozen release bytes and archived generated source inspected locally; rebuilt Linux native artifacts covered by complete remote pre/post hash receipts.',
        next='A pass permits separately registered Linux wire safety only; no strength or automatic promotion.')


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); result = review(a.plan)
    with a.output.open('x') as h: json.dump(result, h, indent=2); h.write('\n')
    print(json.dumps({k: result[k] for k in ('passed', 'processes', 'gatePassed', 'native')}))


if __name__ == '__main__': main()
