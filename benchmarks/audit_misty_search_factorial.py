"""Read-only audit of completed diagnostic evidence; never imports an engine."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_soft_selection.guard_contract import audit_row

ARMS = ('B', 'R', 'S', 'RS')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--allow-emergency-stop', action='store_true',
                   help='Audit a complete evidence set that failed the emergency-count gate; never mark that diagnostic passed')
    a = p.parse_args()
    assert not a.report.exists()
    report = dict(passed=False, auditPassed=False, strengthEvidence=False, gamesAuthorized=False,
                  createdAt=datetime.now(timezone.utc).isoformat(), inputHashes={}, arms={})

    def read(path):
        report['inputHashes'][str(path)] = sha(path)
        return json.loads(path.read_text())

    def lines(path):
        report['inputHashes'][str(path)] = sha(path)
        return [json.loads(line) for line in path.read_text().splitlines()]

    try:
        plan = read(a.plan)
        out = ROOT / plan['output']
        status = read(a.status)
        job = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert job['processPresent'] is False
        assert job['status'] == ('failed' if a.allow_emergency_stop else 'completed')
        assert job['cpuAffinity'] == plan['resources']['cpuAffinity']
        assert job['addressSpaceLimitGiB'] == plan['resources']['addressSpaceLimitGiB']
        assert read(out / 'protocol.json') == plan
        provenance = read(out / 'provenance.json')
        assert provenance['protocolSha256'] == sha(a.plan)
        for key in ('parent', 'refinement'):
            assert provenance[key + 'ManifestSha256'] == plan[key + 'ManifestSha256']
            assert sha(ROOT / plan[key + 'Manifest']) == plan[key + 'ManifestSha256']
        verified = missing = 0
        for name, digest in plan['expectedFilesSha256'].items():
            path = ROOT / name
            if path.exists():
                assert sha(path) == digest, name
                verified += 1
            else:
                assert name.startswith('.build/'), name
                missing += 1
        report['locallyRehashedFiles'] = verified
        report['remoteOnlyArtifacts'] = missing
        report['remoteHashEvidence'] = ('Frozen runner verified registered files before probes; final rehash was not reached after the emergency gate failure.' if a.allow_emergency_stop else 'Frozen runner verified registered files before and after; local audit cannot rehash absent Linux artifacts.')
        progress = read(out / 'progress.json')
        if a.allow_emergency_stop:
            assert progress['status'] == 'stopped; review required'
            assert progress['error'] == "AssertionError('Extra emergency decisions')"
            assert not (out / 'gate.json').exists()
        else:
            assert progress['status'] == 'complete; separate safety and strength protocol required'
            gate = read(out / 'gate.json')
            assert gate['passed'] and gate['decisionsPerArm'] == 95
            assert gate['strengthEvidence'] is False and gate['gamesAuthorized'] is False
        command = read(out / 'reports/commands/report.json')
        assert command['passed'] and command['disabledExecMatched'] and command['rejectedConfigurations'] == 3
        for arm, cmd in command['commands'].items():
            assert ('--tree-refinement' in cmd) == ('R' in arm)
            assert ('--soft-neighborhood' in cmd) == ('S' in arm)
        expected_processes = {'commands'}
        fixed = {}
        for fixture in plan['fixedFixtures']:
            rows = {}
            for arm in fixture['arms']:
                name = 'fixed-' + fixture['name'] + '-' + arm
                expected_processes.add(name)
                row = read(out / 'reports' / name / 'report.json')
                assert row == progress['fixed'][fixture['name']][arm]
                rows[arm] = row
            fixed[fixture['name']] = rows
        assert fixed['below-cap']['B']['result'] == fixed['below-cap']['R']['result']
        b, r = fixed['capacity']['B'], fixed['capacity']['R']
        assert b['interrupted'] and b['trace']['capacityExceptions']
        assert not r['interrupted'] and not r['trace']['capacityExceptions'] and r['trace']['frozen']
        assert r['result']['solution']['iterations'] == 1024 > b['result']['solution']['iterations']
        prefix = r['trace']['frozenAfterCheckpoint']
        assert {s['iterations']: s['policyDigest'] for s in b['trace']['snapshots'] if s['iterations'] <= prefix} == {
            s['iterations']: s['policyDigest'] for s in r['trace']['snapshots'] if s['iterations'] <= prefix}
        report['capacity'] = {arm: {k: row['result']['solution'][k] for k in ('iterations', 'treeNodes')}
                              for arm, row in fixed['capacity'].items()}
        report['selection'] = {arm: {k: row['result']['solution'][k] for k in ('iterations', 'treeNodes')}
                               for arm, row in fixed['selection'].items()}
        for off, on in (('B', 'S'), ('R', 'RS')):
            x, y = fixed['selection'][off], fixed['selection'][on]
            assert x['result']['roots'] == y['result']['roots']
            assert x['result']['riskCounts'] == y['result']['riskCounts']
            assert y['result']['solution']['treeNodes'] > x['result']['solution']['treeNodes']
        for arm in ARMS:
            expected_processes.add('deadline-' + arm)
            row = read(out / 'reports' / ('deadline-' + arm) / 'report.json')
            assert row == progress['deadlines'][arm]
            assert row['interrupted'] and row['forcedCheckpoint'] == row['result']['solution']
        for label in (*ARMS, 'disabled'):
            expected_processes.add('wire-' + label)
            row = read(out / 'reports' / ('wire-' + label) / 'report.json')
            assert row == progress['wire'][label] and row['passed']
            metrics = lines(out / 'reports' / ('wire-' + label) / 'metrics.jsonl')
            assert metrics == [row['metrics']]
            metric = metrics[0]
            assert metric['move'] == row['move'] and metric['budgetSeconds'] == 5
            assert metric['decisionSeconds'] <= row['chargedSeconds'] + .002
            assert bool(metric.get('softNeighborhood')) == ('S' in label)
            audit_row(metric)

        all_rows = {arm: [] for arm in ARMS}
        report['histories'] = []
        report['failedDiagnosticGates'] = []
        assert len(progress['private']) == len(plan['privateCases']) == 4
        for i, entry in enumerate(plan['privateCases']):
            case = read(ROOT / entry['case'])
            assert set(case) == {'side', 'increment', 'events'}
            replay_path = ROOT / entry['sourceReplay']
            assert sha(replay_path) == entry['sourceReplaySha256']
            replay = read(replay_path)
            side = case['side']
            wire_clocks = {}
            for event in replay['protocol']['events']:
                if event['side'] == side and event['direction'] == 'input':
                    try:
                        wire_clocks[event['ply']] = float(event['text'])
                    except ValueError:
                        pass
            prompts = []
            for ply, event in enumerate(case['events']):
                assert set(event) <= {'kind', 'observation', 'ownMove', 'clock'}
                assert event['observation'] == replay['frames'][ply][side]
                kind = 'initial' if ply == 0 else ('own' if (ply % 2 == 1) == (side == 'white') else 'opponent')
                assert event['kind'] == kind
                if kind == 'own':
                    assert event['ownMove'] == replay['frames'][ply]['move']
                else:
                    assert 'ownMove' not in event
                if 'clock' in event:
                    assert event['clock'] == wire_clocks[ply]
                    prompts.append((ply, event['clock']))
            assert len(prompts) == entry['decisions'] and len(case['events']) - 1 == entry['lastPrivatePly']
            group = progress['private'][i]
            assert group['case'] == entry['case']
            assert group['order'] == list(ARMS[i:] + ARMS[:i])
            histories = {}
            rows_by_arm = {}
            for arm in ARMS:
                name = f'private-{i}-{arm}'
                expected_processes.add(name)
                rows = lines(out / 'reports' / name / 'decisions.jsonl')
                summary = read(out / 'reports' / name / 'report.json')
                assert summary == group['summaries'][arm]
                assert len(rows) == summary['decisions'] == len(prompts)
                for (ply, clock), row in zip(prompts, rows):
                    assert row['ply'] == row['endpoint'] == row['snapshot']['endpoint'] == ply
                    assert row['digest'] == row['snapshot']['digest']
                    assert row['inputClockSeconds'] == clock
                    budget = min(max(0., clock - min(.25, .1 * clock)),
                                 min(5., .8 * case['increment'] + max(0., clock - 10.) / 50.))
                    assert abs(row['budgetSeconds'] - budget) < 1e-9
                    assert row['decisionSeconds'] <= budget + .1 and row['virtualBytes'] < 6 * 1024**3
                    assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32
                    assert bool(row.get('softNeighborhood')) == ('S' in arm)
                    audit_row(row)
                assert summary['emergencies'] == sum(r['source'] == 'emergency' for r in rows)
                assert summary['iterations'] == sum(r['iterations'] for r in rows)
                assert summary['treeNodes'] == sum(r['treeNodes'] for r in rows)
                histories[arm] = summary
                all_rows[arm].extend(rows)
                rows_by_arm[arm] = rows
            for arm in ARMS[1:]:
                if histories[arm]['emergencies'] > histories['B']['emergencies']:
                    report['failedDiagnosticGates'].append(dict(case=entry['case'], arm=arm,
                        gate='no extra emergency decisions', candidate=histories[arm]['emergencies'],
                        parent=histories['B']['emergencies']))
                assert [r['digest'] for r in rows_by_arm[arm]] == [r['digest'] for r in rows_by_arm['B']]
            report['histories'].append(dict(case=entry['case'], summaries=histories))
        for arm, rows in all_rows.items():
            assert len(rows) == 95
            report['arms'][arm] = dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                meanSeconds=statistics.mean(r['decisionSeconds'] for r in rows),
                medianSeconds=statistics.median(r['decisionSeconds'] for r in rows),
                meanIterations=statistics.mean(r['iterations'] for r in rows),
                meanNodes=statistics.mean(r['treeNodes'] for r in rows),
                earlyHalfSecond=sum(r['budgetSeconds'] - r['decisionSeconds'] >= .5 for r in rows),
                changedFromB=sum(r['move'] != b['move'] for r, b in zip(rows, all_rows['B'])),
                identicalRootSamplesToB=sum(r['roots'] == b['roots'] for r, b in zip(rows, all_rows['B'])),
                identicalBeliefSizesToB=sum(r['currentWorlds'] == b['currentWorlds'] for r, b in zip(rows, all_rows['B'])),
                maxOverrun=max(r['decisionSeconds'] - r['budgetSeconds'] for r in rows),
                maxVirtualBytes=max(r['virtualBytes'] for r in rows))
        assert {d.name for d in (out / 'processes').iterdir() if d.is_dir()} == expected_processes
        for name in sorted(expected_processes):
            execution = read(out / 'processes' / name / 'execution.json')
            command = read(out / 'processes' / name / 'command.json')
            assert execution['returncode'] == 0 and not execution.get('error')
            assert execution['peakProcessTreeRssBytes'] < 6 * 1024**3
            assert command['cpuLane'] == plan['resources']['cpuAffinity']
            assert command['command'][1].endswith('/benchmarks/misty_thp/launch.py')
            assert command['command'][2:5] == ['--mode', 'off', '--']
        assert bool(report['failedDiagnosticGates']) == a.allow_emergency_stop
        report.update(passed=not report['failedDiagnosticGates'], auditPassed=True,
            processCount=len(expected_processes), privateDecisions=380,
            limitations='Teacher-forced private-history work and contract measurements, not matches, speedup estimates, or proof of better moves. Legality was checked by the frozen remote probe; this audit checks provenance, clocks, retained policies and saved contracts without rerunning engines.')
    except BaseException as error:
        report['error'] = repr(error)
        raise
    finally:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
