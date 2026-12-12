"""Locked Linux portability/clock gate; never schedules strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent


def audit_results(plan, results):
    expected = [a['id'] for a in plan['attempts']]
    assert list(results) == expected and len(set(expected)) == len(expected)
    assert all(r['passed'] for r in results.values())
    parent = results['integration-parent']['fingerprint']
    assert parent == results['integration-off']['fingerprint'] == results['integration-abort']['fingerprint']
    assert results['integration-on']['sampling'][0]['applied']
    for mode in ['abort', 'deadline']:
        r = results['partial-'+mode]
        assert r['originalUniformRootsRetained'] and r['privateSnapshotUnchanged']
        assert r['scoredBeforeInterruption'] == plan['partialScoreCalls']
        assert r['virtualBytes'] < 6*1024**3
    cases = [results[c['id']] for c in plan['cases']]
    assert all(r['case'] == c for r, c in zip(cases, plan['cases']))
    assert sum(r['applied'] for r in cases) >= 24
    assert all(t['seconds'] <= .30 for r in cases for t in r['timing'])
    # Portability/safety replication, not a second opportunity to select on
    # scalar surrogate scores already inspected on Mac.
    games = [results[c['id']] for c in plan['wireCases']]
    assert all(r['seed'] == c['seed'] and r['color'] == c['color'] for r, c in zip(games, plan['wireCases']))
    assert len(games) == 4 and sum(g['applied'] for g in games) >= 2
    return dict(passed=True, processes=len(results), wireGames=len(games),
        wirePlies=sum(g['plies'] for g in games),
        wireSamplerCalls=sum(g['samplerCalls'] for g in games),
        wireApplied=sum(g['applied'] for g in games),
        timedPrivateProposals=sum(r['applied'] for r in cases),
        strengthGamesAuthorized=False, strengthEvidence=False, defaultChanged=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = json.loads(a.plan.read_text())
    assert plan['status'] == 'registered' and not plan['strengthGamesAuthorized']
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], strengthGames=0)
    def record(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)
    record()
    try:
        with compute_slot(plan['id']) as slot:
            completed_absent(plan['afterJob'])
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            identity = json.loads((ROOT/plan['frozenParent']).read_text())
            assert identity['flags'] == plan['flags']
            def verify():
                verify_files(plan); verify_files(manifest)
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            verify()
            mechanism = json.loads((ROOT/plan['localMechanismGate']).read_text())
            assert mechanism['passed'] and mechanism['mechanismPassed']
            assert json.loads((ROOT/plan['localSafetyGate']).read_text())['passed']
            save(out/'protocol.json', plan); save(out/'hardware.json', hardware_gate())
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            end = time.monotonic()+plan['wallSeconds']; results = {}; admitted = set()
            for attempt in plan['attempts']:
                group = attempt['admissionGroup']
                if group not in admitted:
                    record(status='waiting for host readiness', active=None, pending=attempt['id'])
                    admission.wait(group); admitted.add(group)
                verify(); hardware_gate(); assert time.monotonic() < end
                folder = out/attempt['id']
                args = [manifest['stockfish'] if v == '@STOCKFISH' else str(folder) if v == '@OUTPUT' else v for v in attempt['args']]
                entry = dict(id=attempt['id'], status='running'); progress['attempts'].append(entry)
                record(status='running', active=attempt['id'], pending=None)
                execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode', 'off', '--', manifest['python'], ROOT/attempt['script'], *args], folder, 0,
                    timeout=min(attempt['timeoutSeconds'], end-time.monotonic()), slot_fd=slot)
                entry.update(status='completed' if execution['returncode'] == 0 else 'failed', **execution)
                record(active=None)
                assert execution['returncode'] == 0 and execution['peakProcessTreeRssBytes'] < 6*1024**3
                result = json.loads((folder/attempt['resultFile']).read_text())
                assert result['passed']; results[attempt['id']] = result
            verify()
            gate = audit_results(plan, results)
            gate['protocolSha256'] = sha(a.plan)
            save(out/'gate.json', gate)
            record(status='completed; separate strength protocol required', gate=gate)
    except BaseException as error:
        record(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
