"""Read-only independent audit of the completed Linux early-scan preflight."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    a = p.parse_args()
    assert not a.report.exists()
    report = dict(passed=False, strengthEvidence=False, defaultPromotion=False)
    try:
        plan, status = read(a.plan), read(a.status)
        job = next(j for j in status['jobs'] if j['id'] == plan['id'])
        assert job['status'] == 'completed' and job['exitCode'] == 0 and not job['processPresent']
        assert datetime.fromisoformat(status['checkedAt']) >= datetime.fromisoformat(job['completedAt'])
        assert job['cpuAffinity'] == plan['resources']['cpuAffinity']
        assert job['addressSpaceLimitGiB'] == plan['resources']['addressSpaceLimitGiB']
        out = ROOT / plan['output']
        gate, progress = read(out / 'gate.json'), read(out / 'progress.json')
        assert read(out / 'protocol.json') == plan
        assert gate['passed'] and gate['protocolSha256'] == sha(a.plan)
        assert not gate['strengthGamesAuthorized'] and not gate['strengthEvidence']
        assert progress['status'] == 'completed; separate safety and strength protocol required'
        assert progress['active'] is None and progress['strengthGames'] == 0
        assert [x['id'] for x in progress['attempts']] == [x['id'] for x in plan['attempts']]
        assert all(x['status'] == 'completed' and x['returncode'] == 0 for x in progress['attempts'])
        assert gate['processes'] == len(plan['attempts']) == 9
        manifest = read(ROOT / plan['manifest'])
        remote_root = str(Path(manifest['python']).parents[4])
        assert Path(manifest['python']).parents[3].name == '.build'
        files = [a.plan, a.status, out/'gate.json', out/'progress.json', out/'protocol.json', Path(__file__)]
        results = {}
        wait = 0.0
        for attempt in plan['attempts']:
            folder = out / attempt['id']
            execution, command = read(folder/'execution.json'), read(folder/'command.json')
            assert execution['returncode'] == 0 and 'error' not in execution
            assert 0 <= execution['peakProcessTreeRssBytes'] < 6 * 1024**3
            assert execution['elapsedSeconds'] <= attempt['timeoutSeconds'] + 1
            expected = [manifest['python'], remote_root+'/benchmarks/misty_thp/launch.py',
                        '--mode', 'off', '--', manifest['python'], remote_root+'/'+attempt['script']]
            expected += [manifest['stockfish'] if v == '@STOCKFISH' else remote_root+'/'+plan['output']+'/'+attempt['id'] if v == '@OUTPUT' else v for v in attempt['args']]
            assert command['command'] == expected and command['cpuLane'] == plan['resources']['cpuAffinity']
            result = json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1])
            assert result['passed']
            if 'decision' in result:
                row = result['decision']
                assert row['virtualBytes'] < 6 * 1024**3
                assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
                assert row['source'] in ('search', 'search_checkpoint')
                if attempt['id'] == 'commit-deadline':
                    # This check deliberately expires the turn after a completed
                    # commit; the labelled error is the injected event itself.
                    assert result['faultInjection'] == 'commit-deadline'
                    assert row['error'] == 'whole-turn commit deadline'
                else:
                    assert not row['error']
            results[attempt['id']] = result
            log = out/'host-admission'/(attempt['id']+'.jsonl')
            observations = [json.loads(line) for line in log.read_text().splitlines()]
            needed = plan['hostAdmission']['consecutiveSamples']
            assert len(observations) >= needed and observations[-1]['consecutive'] == needed
            for r in observations[-needed:]:
                assert r['eligible'] and all(r['checks'].values())
                assert r['load1'] <= 256 * plan['hostAdmission']['maximumLoadPerLogicalCPU']
                assert r['cpuPressure'] <= plan['hostAdmission']['maximumCpuPressureAvg10']
                assert r['memoryPressure'] <= plan['hostAdmission']['maximumMemoryFullAvg10']
            wait += observations[-1]['elapsedSeconds']
            files += [folder/'execution.json', folder/'command.json', folder/'stdout.txt', folder/'stderr.txt', log]
        assert wait <= plan['hostAdmission']['maximumTotalWaitSeconds'] + 1
        assert results['parent']['fingerprint'] == results['off']['fingerprint'] == results['on']['fingerprint']
        assert results['deadline']['decision']['iterations'] == 64
        assert results['deadline']['decision']['searchInterrupted']
        assert results['commit-deadline']['decision']['source'] == 'search_checkpoint'
        assert results['commit-deadline']['decision']['retainedCommitUsed']
        # Verify both complete wire streams, not just the summary's pass bit.
        wire_summary = []
        for color in ('white', 'black'):
            folder = out/('wire-'+color)
            replay, audit = read(folder/'replay.json'), read(folder/'audit.json')
            assert audit['passed'] and not audit['strengthEvidence']
            assert not replay.get('failedSide') and replay['result'] != '*'
            assert len(replay['frames'])-1 == audit['plies'] <= plan['wire']['maxPlies']
            assert audit['color'] == color
            commands = read(folder/'commands.json')
            expected_commands = [[manifest['python'], remote_root+'/benchmarks/misty_early_guard/adapter.py',
                *plan['flags'], *(['--early-king-guard'] if index == 0 else []),
                '--seed', str(audit['seed']+index*1000000), '--stockfish', manifest['stockfish'],
                '--metrics', remote_root+'/'+plan['output']+'/wire-'+color+'/'+name+'.jsonl']
                for index, name in enumerate(('candidate','parent'))]
            assert commands == (expected_commands if color == 'white' else expected_commands[::-1])
            counts = {}
            for index, name in enumerate(('candidate', 'parent')):
                path = folder/(name+'.jsonl')
                rows = [json.loads(line) for line in path.read_text().splitlines()]
                side = color if index == 0 else ('black' if color == 'white' else 'white')
                expected_plies = list(range(0 if side == 'white' else 1, audit['plies'], 2))
                assert [r['ply'] for r in rows] == expected_plies
                for row in rows:
                    assert row['move'] == replay['frames'][row['ply']+1]['move']
                    assert row['snapshot']['endpoint'] == row['endpoint'] == row['ply']
                    assert row['snapshot']['digest'] == row['digest']
                    assert row['decisionSeconds'] <= row['budgetSeconds']+.1
                    assert row['virtualBytes'] < 6*1024**3
                    if row['source'].startswith('search'):
                        g = row['kingGuard']
                        assert g['completed'] and g['endpoint'] == row['endpoint'] and g['digest'] == row['digest']
                        assert g['output'] == row['move']
                        if index == 0: assert g['computedBeforeSearch']
                counts[name] = dict(decisions=len(rows), emergencies=sum(r['source']=='emergency' for r in rows),
                    searchDecisions=sum(r['source'].startswith('search') for r in rows))
                files.append(path)
            assert counts['candidate']['searchDecisions'] == audit['candidateSearchDecisions']
            assert counts['candidate']['emergencies'] == audit['candidateEmergencyDecisions']
            assert counts['parent']['emergencies'] == audit['parentEmergencyDecisions']
            files += [folder/'replay.json', folder/'audit.json', folder/'commands.json']
            wire_summary.append(dict(color=color, **counts))
        report['wireSummary'] = wire_summary
        local, remote_only = [], []
        for name, digest in plan['expectedFilesSha256'].items():
            if (ROOT/name).exists():
                assert sha(ROOT/name) == digest, name
                local.append(name)
            else:
                remote_only.append(name)
        report.update(passed=True, processes=9, admissionSeconds=wait, job=job,
                      healthySearchParity=True, bothDeadlinePathsPassed=True,
                      localPinsChecked=local, remotelyVerifiedPinsAbsentLocally=remote_only,
                      hashes={str(f.resolve()): sha(f) for f in files},
                      limitation='No strength claim; only separately registered safety/screens may follow.')
    except Exception as error:
        report['error'] = repr(error)
        import traceback
        report['traceback'] = traceback.format_exc()
    report['checkedAt'] = datetime.now(timezone.utc).isoformat()
    a.report.parent.mkdir(parents=True, exist_ok=True)
    with a.report.open('x') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps({k: report[k] for k in ('passed', 'processes', 'admissionSeconds', 'error') if k in report}))
    if not report['passed']: raise SystemExit(1)


if __name__ == '__main__': main()
