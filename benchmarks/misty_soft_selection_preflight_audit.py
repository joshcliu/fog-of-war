"""Saved-data-only audit of V2. Does not import the engine or launch compute."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--remote-status', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    assert not a.report.exists(), 'Never overwrite an audit'
    report = dict(passed=False, remoteTerminalVerified=False, strengthEvidence=False,
                  createdAt=datetime.now(timezone.utc).isoformat(), inputHashes={}, private=[])

    def read(path):
        report['inputHashes'][str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        return json.loads(path.read_text())

    try:
        plan = read(a.plan)
        status = read(a.remote_status)
        job = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert job['status'] == 'completed' and job['exitCode'] == 0 and job['processPresent'] is False
        assert job['cpuAffinity'] == plan['resources']['cpuAffinity'] and job['addressSpaceLimitGiB'] == 8
        assert datetime.fromisoformat(plan['registeredAt']) < datetime.fromisoformat(job['startedAt'])
        report.update(remoteTerminalVerified=True, remoteVerifiedAt=status['checkedAt'])
        out = ROOT / plan['output']
        progress, gate = read(out / 'progress.json'), read(out / 'gate.json')
        assert read(out / 'protocol.json') == plan
        assert progress['status'] == 'complete; separate game protocol required' and gate['passed']
        manifest = read(out / 'manifest.json')
        assert manifest == read(ROOT / plan['baselineManifest'])
        remote_only = []
        for name, expected in {**manifest['expectedFilesSha256'], **plan['expectedFilesSha256']}.items():
            path = ROOT / name
            if path.exists():
                assert hashlib.sha256(path.read_bytes()).hexdigest() == expected, name
            else:
                assert name.startswith(('.build/', 'results/sketch5-2026-10-25/incumbent/reference/assets/')), name
                remote_only.append(name)
        report['remoteRuntimeChecks'] = remote_only

        def output(name):
            execution = read(out / name / 'execution.json')
            assert execution['returncode'] == 0 and not execution.get('error'), name
            data = (out / name / 'stdout.txt').read_text()
            return json.loads(data.splitlines()[-1]) if data.strip() else None

        def command_check(name, seed, mode=None, enabled=None, case=None):
            record = read(out / name / 'command.json')
            assert record['cpuLane'] == plan['resources']['cpuAffinity']
            command = record['command']
            assert command[0] == manifest['python']
            assert command[command.index('--seed')+1] == str(seed)
            if mode is not None:
                assert command[command.index('--mode')+1] == mode
            if enabled is not None:
                assert ('--soft-neighborhood' in command) == enabled
            if case is not None:
                assert command[command.index('--case')+1].endswith('/'+case)

        contract = output('guard-contract')
        assert contract == progress['guardContract'] == gate['guardContract']
        assert contract['passed'] and len(contract['checks']) == 5
        for i in range(2):
            for mode in ('parent', 'off'):
                command_check(f'parity-{i}-{mode}', plan['paritySeed']+i, mode=mode, case=plan['fixedCases'][i])
            parent, off = output(f'parity-{i}-parent'), output(f'parity-{i}-off')
            assert parent['result'] == off['result'] and parent['parameters'] == off['parameters']
            deadline = output(f'deadline-{i}')
            command_check(f'deadline-{i}', plan['deadlineSeed']+i, mode='on', case=plan['fixedCases'][-1])
            assert deadline['softNeighborhood'] and deadline['interrupted'] and deadline['trace']['frozen']
            assert deadline['result']['solution']['iterations'] == deadline['trace']['forcedAt']
        for i, mode in enumerate(('parent', 'off', 'on')):
            command_check('wire-'+mode, plan['wireSeed']+i, mode=mode)
            output('wire-' + mode)
            wire = read(out / ('wire-output-' + mode) / 'report.json')
            assert wire['passed'] and wire['mode'] == mode
            row = wire['metrics']
            assert row['inputClockSeconds'] == 180 and row['budgetSeconds'] == 5
            assert row['decisionSeconds'] <= wire['chargedSeconds'] + .002
            assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['move'] == wire['move'] and bool(row.get('softNeighborhood')) == (mode == 'on')
            audit_row(row)
        candidate_emergencies = control_emergencies = total = 0
        for i, case_path in enumerate(plan['privateCases']):
            case = read(ROOT / case_path)
            prompts = [(ply, e) for ply, e in enumerate(case['events']) if 'clock' in e]
            provenance = plan['privateProvenance'][i]
            assert provenance['case'] == case_path and provenance['decisions'] == len(prompts)
            replay_path = ROOT / provenance['sourceReplay']
            assert hashlib.sha256(replay_path.read_bytes()).hexdigest() == provenance['sourceReplaySha256']
            replay = read(replay_path)
            side = case['side']
            assert set(case) == {'side', 'increment', 'events'}
            assert case['increment'] == replay['timeControl']['incrementSeconds']
            for ply, event in enumerate(case['events']):
                frame = replay['frames'][ply]
                own = ply > 0 and (ply % 2 == 1) == (side == 'white')
                expected = dict(kind='initial' if ply == 0 else 'own' if own else 'opponent',
                                observation=frame[side])
                if own:
                    expected['ownMove'] = frame['move']
                if ply % 2 == (side == 'black') and ply < replay['frames'][-1]['ply']:
                    expected['clock'] = frame['clocks'][0 if side == 'white' else 1]
                assert event == expected, 'Private case differs from recorded perspective'
            stats = {}
            for enabled in (False, True):
                arm = 'on' if enabled else 'off'
                command_check(f'private-{i}-{arm}', plan['privateSeed']+i, enabled=enabled, case=case_path)
                output(f'private-{i}-{arm}')
                path = out / f'private-output-{i}-{arm}/decisions.jsonl'
                report['inputHashes'][str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                assert len(rows) == len(prompts)
                for row, (ply, event) in zip(rows, prompts):
                    assert row['ply'] == ply and row['inputClockSeconds'] == event['clock']
                    assert bool(row.get('softNeighborhood')) == enabled
                    clock = event['clock']
                    budget = min(max(0., clock-min(.25, .10*clock)),
                                 min(5., .8*case['increment']+max(0., clock-10.)/50.))
                    assert abs(row['budgetSeconds']-budget) < 1e-9
                    assert row['decisionSeconds'] <= budget + .1
                    assert row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= 8192
                    audit_row(row)
                stats[arm] = dict(decisions=len(rows), emergencies=sum(r['source'] == 'emergency' for r in rows),
                    cancelledOptionalGuards=sum(sum(not g['completed'] for g in r['guards']) for r in rows))
                saved = read(out / f'private-output-{i}-{arm}/summary.json')
                assert all(saved[k] == v for k, v in stats[arm].items())
            assert stats['on']['emergencies'] <= stats['off']['emergencies']
            total += stats['on']['decisions']
            candidate_emergencies += stats['on']['emergencies']
            control_emergencies += stats['off']['emergencies']
            report['private'].append(dict(case=case_path, **stats))
        assert total == plan['expectedPairedPrivateDecisions'] == gate['pairedPrivateDecisions']
        assert candidate_emergencies == gate['candidateEmergencies']
        assert control_emergencies == gate['controlEmergencies']
        report.update(passed=True, pairedPrivateDecisions=total, candidateEmergencies=candidate_emergencies,
                      controlEmergencies=control_emergencies)
    except Exception as error:
        report['error'] = repr(error)
    a.report.parent.mkdir(parents=True, exist_ok=True)
    with a.report.open('x') as stream:
        json.dump(report, stream, indent=2)
        stream.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('inputHashes', 'private', 'remoteRuntimeChecks')}))
    if not report['passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
