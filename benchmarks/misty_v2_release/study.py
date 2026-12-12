"""Build a frozen release archive and gate two sequential deployment smokes."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_submission.bootstrap_checks import branch_checks, flags


def read(path):
    return json.loads(Path(path).read_text())


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args()
    plan = read(a.plan)
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], uploaded=False,
                 defaultChanged=False, strengthEvidence=False)
    def record(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', state)
    record()
    # Export owns the lock separately; the remote worker retains its source lock
    # throughout this entire job. No nested compute-slot acquisition.
    import subprocess
    try:
        verify_files(plan)
        manifest = read(ROOT/plan['manifest'])
        exp = subprocess.run([manifest['python'], str(ROOT/'benchmarks/misty_v2_release/export.py'),
                              '--plan', str(ROOT/plan['exportPlan'])], check=False)
        assert exp.returncode == 0, 'Export failed; preserved separately'
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            assert flags(ROOT/'submission/misty_v2/launch.py') == plan['flags']
            branches = branch_checks()
            assert len(branches) == 12
            save(out/'bootstrap-checks.json', dict(passed=True, cases=branches))
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'],
                                      out/'host-admission')
            def run(label, command, timeout):
                verify_files(plan)
                record(status='waiting for host readiness', active=None, pending=label)
                admission.wait(label)
                attempt = dict(id=label, status='running')
                state['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                execution = run_logged(command, out/label, 0, timeout=timeout, slot_fd=slot)
                attempt.update(execution, status='completed' if execution['returncode']==0 else 'failed')
                record(active=None)
                assert execution['returncode'] == 0, 'Preserved failed stage: '+label
                assert execution['peakProcessTreeRssBytes'] < 3*1024**3, 'Sampled aggregate RSS gate'
                verify_files(plan)
            run('relocated-imports', [manifest['python'], '-I', '-S', '-B',
                str(ROOT/'benchmarks/misty_v2_release/probe.py'), '--payload',
                str(ROOT/plan['exportOutput']/'payload'), '--output', str(out/'import-result.json')], 90)
            assert read(out/'import-result.json')['passed']
            games = []
            for color in ('black','white'):
                folder = out/('smoke-'+color)/'game'
                run('smoke-'+color, [manifest['python'], str(ROOT/'benchmarks/misty_v2_release/smoke.py'),
                    '--plan', str(a.plan.resolve()), '--color', color, '--output', str(folder)], 3000)
                result = read(folder/'result.json')
                assert result['passed'] and result['writableLogBytes'] < 64*1024**2
                games.append(result)
            verify_files(plan)
            save(out/'gate.json', dict(passed=True, bootstrapCases=12, deploymentGames=games,
                isolatedImports=True, actualGvisorTested=False, arenaPythonTested=False,
                sampledAggregateRssBelowGiB=3, artifact='misty-v2-rc1-unvalidated.zip',
                strengthEvidence=False, uploaded=False, defaultChanged=False,
                next='Independent package audit and fresh stronger-opponent validation. Exact course sandbox remains unverified.'))
            record(status='completed; native Linux deployment checks passed; arena and strength validation pending')
    except BaseException as error:
        record(status='failed; preserve evidence', error=repr(error), active=None)
        raise


if __name__ == '__main__':
    main()
