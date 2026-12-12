"""Read-only accounting of sealed diagnostic artifacts; never imports a bot."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return json.loads(path.read_text())


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def review(plan_path):
    plan = read(plan_path)
    base = ROOT / plan['output']
    assert read(base / 'protocol.json') == plan
    for name, expected in plan['hashes'].items():
        assert digest(ROOT / name) == expected, name
    progress = read(base / 'progress.json')
    gate = read(base / 'gate.json')
    assert progress['status'] == 'completed'
    assert not (base / 'failure.json').exists()
    contracts = read(base / 'contracts/result.json')
    assert contracts['passed'] and contracts['defaultOffDelegates'] and contracts['unwindRestores']
    assert contracts['arithmetic']['passed'] and contracts['toy']['passed']
    toy = contracts['toy']
    assert abs(toy['safeDual']['worstMargin'] - .5) <= .01
    assert abs(toy['unsafeDual']['resolveObjective'] + .025) <= .01
    assert toy['unsafeDual']['resolveObjective'] >= toy['unsafeResolveControl']['resolveObjective'] - .01

    features = read(base / 'selection/cases.json')
    assert features['refereeTruthIncluded'] is False
    cases = features['cases']
    groups = read(base / 'comparisons.json')
    assert len(cases) == len(groups)
    labels = ['contracts', 'selection']
    policy_changes = final_changes = activations = 0
    parent_changes = []
    evidence_hashes = {}
    elapsed = []
    for i, (case, group) in enumerate(zip(cases, groups)):
        assert group['case'] == case['id']
        assert case['privateInputsOnly'] and not case['originalTimedTrajectoryReproduced']
        assert case['seed'] == plan['seedStart'] + i
        arms = ['parent', 'resolve', 'dual'] if i % 2 == 0 else ['dual', 'resolve', 'parent']
        if i < 2:
            arms.append('off')
        assert set(group['results']) == set(arms)
        for arm in arms:
            label = f'case-{i}-{arm}'
            labels.append(label)
            result_path = base / label / 'result.json'
            row_path = base / label / 'decision.json'
            result, row = read(result_path), read(row_path)
            assert result == group['results'][arm]
            assert result['passed'] and result['case'] == case['id'] and result['arm'] == arm
            assert result['privateInputsOnly'] and result['rerootedSavedSupport']
            assert result['newGames'] == 0 and result['strengthEvidence'] is False
            assert row['source'] == 'search' and row['error'] is None
            assert not row['searchInterrupted'] and not row['guardIncomplete']
            assert row['kingGuard']['completed'] and row['iterations'] == plan['iterations']
            assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['uci']['hardKills'] == row['uci']['restarts'] == 0
            for key in ('move', 'roots', 'iterations', 'treeNodes', 'endpoint', 'digest', 'snapshot', 'commits'):
                assert result['fingerprint'][key] == row[key]
            assert result['fingerprint']['values'] == row['kingGuard']['values']
            assert result['fingerprint']['risk'] == row['kingGuard']['counts']
            elapsed.append(row['decisionSeconds'])
            for path in (result_path, row_path):
                evidence_hashes[str(path.relative_to(ROOT))] = digest(path)
        rs = group['results']
        if i < 2:
            assert rs['parent']['fingerprint'] == rs['off']['fingerprint']
        p = rs['resolve']['fingerprint']['policy']
        q = rs['dual']['fingerprint']['policy']
        policy_changes += sum(abs(p.get(k, 0) - q.get(k, 0)) for k in p.keys() | q.keys()) > 1e-6
        final_changes += rs['resolve']['fingerprint']['move'] != rs['dual']['fingerprint']['move']
        activations += rs['dual']['mechanism']['gadgets'][0]['blendedUpdates'] > 0
        if rs['parent']['fingerprint']['move'] != rs['resolve']['fingerprint']['move']:
            parent_changes.append(dict(case=case['id'], parent=rs['parent']['fingerprint']['move'],
                                       noBoostResolve=rs['resolve']['fingerprint']['move'],
                                       dual=rs['dual']['fingerprint']['move']))
    assert [a['label'] for a in progress['attempts']] == labels
    for attempt in progress['attempts']:
        assert attempt['returncode'] == 0
        assert 0 <= attempt['elapsedSeconds'] <= plan['processSeconds'] + 2
        assert 0 <= attempt['peakProcessTreeRssBytes'] < 6 * 1024 ** 3
    assert digest(base / 'selection/cases.json') == gate['privateInputsSha256']
    assert (len(cases), activations, policy_changes, final_changes) == (
        gate['cases'], gate['activatedCases'], gate['changedPoliciesVsNoBoostResolve'],
        gate['changedFinalMovesVsNoBoostResolve'])
    expected = len(cases) >= 12 and activations >= 4 and policy_changes >= 2 and final_changes >= 1
    assert gate['passed'] == progress['gatePassed'] == expected
    assert gate['integrityPassed'] and gate['defaultOffParityCases'] == min(2, len(cases))
    for name in ('protocol.json', 'gate.json', 'progress.json', 'comparisons.json',
                 'contracts/result.json', 'selection/cases.json'):
        path = base / name
        evidence_hashes[str(path.relative_to(ROOT))] = digest(path)
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), inspectionPassed=True,
                candidateGatePassed=expected, protocolSha256=digest(plan_path),
                verifiedInputHashes=len(plan['hashes']), privateInputsHashVerified=True,
                cases=len(cases), completedProcesses=len(labels), activatedCases=activations,
                changedPoliciesVsNoBoostResolve=policy_changes,
                changedFinalMovesVsNoBoostResolve=final_changes,
                defaultOffParityCases=min(2, len(cases)),
                parentToNoBoostFinalChanges=parent_changes,
                decisionSecondsRange=[min(elapsed), max(elapsed)],
                remoteNativeHashes='Checked by locked remote runner before and after every process; not independently re-executed locally.',
                evidenceHashes=evidence_hashes, newGames=0, strengthEvidence=False,
                next='Preserve failed applicability gate; no added cases, rerolls or game launch.' if not expected else 'Separate safety protocol required.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = review(args.plan)
    with args.output.open('x') as handle:
        json.dump(result, handle, indent=2)
        handle.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'evidenceHashes'}))


if __name__ == '__main__':
    main()
