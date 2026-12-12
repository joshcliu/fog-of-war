"""Read-only independent audit of a terminal tactical integration diagnostic."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
def read(path): return json.loads(Path(path).read_text())
def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def useful(r):
    q = r['refresh'] or {}
    return bool(q.get('committed') and q.get('changedLeaves', 0) > 0
        and q.get('refreshedPolicyPublished') and q.get('resolvedIterations', 0) >= 32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); out = ROOT/plan['output']
    assert plan == read(out/'protocol.json')
    progress = read(out/'progress.json'); gate = read(out/'gate.json')
    assert gate['passed'] and gate['integrityPassed'] and not gate['strengthEvidence']
    for path, sha in plan['hashes'].items(): assert digest(ROOT/path) == sha, path
    expected = {'uci-0-off', 'interrupt-0-b'}
    expected |= {f'fixed-{i}-{arm}' for i in range(4) for arm in ('parent', 'off', 'b', 'a-parent', 'a', 'ab')}
    expected |= {f'controller-{i}-{arm}' for i in range(4) for arm in ('parent', 'a', 'b', 'ab')}
    assert len(progress['attempts']) == len(expected) == 42
    assert {x['label'] for x in progress['attempts']} == expected
    reports = {}
    for step in progress['attempts']:
        name = step['label']; assert step['status'] == 'completed' and step['returncode'] == 0
        assert step['peakProcessTreeRssBytes'] < 6*1024**3
        assert all(step[k] == v for k, v in read(out/name/'execution.json').items())
        r = read(out/name/'result.json'); reports[name] = r
        assert r['passed'] and not r['strengthEvidence'] and r['newGames'] == 0
        if name == 'uci-0-off':
            assert r['realDepth4']['completedDepth4'] and r['realDepth4']['depth'] >= 4
            assert r['depth1CacheUnchanged'] and r['oldResponseDrained'] and r['noHardKills']
            continue
        assert r['privateInputsOnly']
        f = r['fingerprint']; policy = f['policy']
        assert f['treeNodes'] <= 8192 and 0 < len(f['roots']) <= 32
        assert policy and all(math.isfinite(v) and v >= 0 for v in policy.values())
        assert abs(sum(policy.values())-1) < 1e-6
        assert all(math.isfinite(v) for v in f['values'].values())
        q = r['refresh']
        if q and q.get('committed'):
            assert q['updatedLeaves'] == q['rootCount']*len(q['selectedActions'])
            assert 0 <= q['changedLeaves'] <= q['updatedLeaves'] <= 128
            assert q['requiredIterations'] == q['oldIterations']+32
            assert len(q['selectedActions']) == len(set(q['selectedActions'])) <= 4
            for query in q['queries']:
                assert math.isfinite(query['value']) and -1 <= query['value'] <= 1
                if query.get('source') != 'exact king-capture override':
                    assert query['completedDepth4'] and query['depth'] >= 4
            current = hashlib.sha256(json.dumps(sorted(policy.items()), separators=(',', ':')).encode()).hexdigest()
            if f['iterations'] >= q['requiredIterations']:
                assert q['refreshedPolicyPublished'] and q['resolvedIterations'] >= 32
                assert current == q['afterPolicySha256']
            else: assert current == q['beforePolicySha256']
        if name.startswith('controller-'):
            row = r['decision']
            assert row['source'] in ('search', 'search_checkpoint') and row['kingGuard']['completed']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['snapshot'] == r['before']['snapshot']
            assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
    for i in range(4):
        for old, off in [('parent', 'off'), ('a-parent', 'a')]:
            x, y = (reports[f'fixed-{i}-{arm}'] for arm in (old, off))
            assert x['before'] == y['before'] and x['fingerprint'] == y['fingerprint']
            assert x['interrupted'] == y['interrupted']
            assert x['trace']['checkpoints'] == y['trace']['checkpoints']
            assert x['trace']['stops'] == y['trace']['stops']
        for stage, arms in [('fixed', ('parent', 'off', 'b', 'a-parent', 'a', 'ab')),
                            ('controller', ('parent', 'a', 'b', 'ab'))]:
            group = [reports[f'{stage}-{i}-{arm}'] for arm in arms]
            assert all(r['before'] == group[0]['before'] and r['fingerprint']['roots'] == group[0]['fingerprint']['roots'] for r in group)
            if stage == 'controller':
                assert all(r['decision']['budgetSeconds'] == group[0]['decision']['budgetSeconds'] for r in group)
    interruption = reports['interrupt-0-b']
    assert interruption['retainedPolicyVerified'] and interruption['interrupted']
    assert interruption['fingerprint']['iterations'] == 1
    eligibility = {}
    for arm in ('b', 'ab'):
        fixed = [reports[f'fixed-{i}-{arm}'] for i in range(4)]
        controllers = [reports[f'controller-{i}-{arm}'] for i in range(4)]
        f, c = sum(map(useful, fixed)), sum(map(useful, controllers))
        captures = sum(useful(r) and any(v > 0 for v in r['refresh']['selectedCaptureValues'].values()) for r in fixed+controllers)
        eligibility[arm] = dict(fixedCompletedBatches=f, controllerCompletedBatches=c,
            completedCaptureBatches=captures, passed=f >= 2 and c >= 2 and captures >= 1)
    assert eligibility == gate['eligibility']
    manifest = read(out/'manifest.json')
    assert not manifest['nativeRebuilt'] and not manifest['defaultEnabled']
    assert sorted(manifest['changedSourceFiles']) == ['fow_rust/src/lib.rs', 'src/fow_bounded.py', 'src/fow_chess/cfr/gt_cfr.py']
    result = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
        sourcePinsVerified=len(plan['hashes']), completedProcesses=42, eligibility=eligibility,
        defaultOffParity=True, existingAParity=True, realUciValidated=True,
        interruptedPolicyRetained=True, newGames=0, strengthEvidence=False, defaultChanged=False,
        limitations=['Correlated development histories and historical root exports are not strength evidence.',
            'Additional queries share the native Stockfish transposition table; only Python evaluation caches are separate.',
            'Thirty-two re-solve iterations are a publication minimum, not a convergence certificate.',
            'Passing arms still need independent ordinary-history safety and complete registered strength screens.'])
    with a.output.open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'limitations'}))


if __name__ == '__main__': main()
