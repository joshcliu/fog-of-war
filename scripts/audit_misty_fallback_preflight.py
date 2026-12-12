"""Read-only independent audit of the completed Linux fallback preflight."""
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
        assert not gate['gamesAuthorized'] and not gate['strengthEvidence']
        assert progress['status'] == 'completed; safety and strength protocol required'
        assert progress['active'] is None and progress['strengthGames'] == 0
        assert [x['id'] for x in progress['attempts']] == [x['id'] for x in plan['attempts']]
        assert all(x['status'] == 'completed' and x['returncode'] == 0 for x in progress['attempts'])
        assert gate['processes'] == len(plan['attempts']) == 10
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
            expected += [manifest['stockfish'] if v == '@STOCKFISH' else v for v in attempt['args']]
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
        assert results['parent']['fingerprint'] == results['shield']['fingerprint'] == results['off']['fingerprint'] == results['on']['fingerprint']
        assert results['deadline']['decision']['iterations'] == 64
        assert results['deadline']['decision']['searchInterrupted']
        assert results['commit-deadline']['decision']['source'] == 'search_checkpoint'
        assert results['commit-deadline']['decision']['retainedCommitUsed']
        local, remote_only = [], []
        for name, digest in plan['expectedFilesSha256'].items():
            if (ROOT/name).exists():
                assert sha(ROOT/name) == digest, name
                local.append(name)
            else:
                remote_only.append(name)
        report.update(passed=True, processes=10, admissionSeconds=wait, job=job,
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
