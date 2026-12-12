"""Sequential, locked fixed-work solver/controller parity; no games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan',type=Path,required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT/plan['output']
    out.mkdir(parents=True,exist_ok=False)
    progress = dict(status='waiting',pairs=[],attempts=[],strengthGames=0)
    def checkpoint(**kw):
        progress.update(kw,checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json',progress)
    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            completed_absent(plan['afterJob'])
            gate = json.loads((ROOT/plan['preflightSummary']).read_text())
            assert gate['passed'] and len(gate['checks']) == 12
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            identity = json.loads((ROOT/plan['frozenIdentity']).read_text())
            def provenance():
                verify_files(plan)
                verify_files(manifest)
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            provenance()
            save(out/'protocol.json',plan)
            save(out/'hardware.json',hardware_gate())
            admission = HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            deadline = time.monotonic()+plan['wallSeconds']
            for i,seed in enumerate(plan['seeds']):
                checkpoint(status='waiting for host readiness',active=None)
                admission.wait(str(seed))
                rows = []
                for arm in (['parent','off','on'] if i%2 == 0 else ['on','off','parent']):
                    provenance()
                    label = f'{seed}-{arm}'
                    attempt = dict(seed=seed,arm=arm,status='running')
                    progress['attempts'].append(attempt)
                    checkpoint(status='parity',active=label)
                    left = deadline-time.monotonic()
                    assert left > 0, 'Registered wall budget exhausted'
                    result = run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                        '--mode','off','--',manifest['python'],ROOT/'benchmarks/misty_idle_budget/parity_probe.py',
                        '--arm',arm,'--case',ROOT/plan['case'],'--seed',seed,
                        '--stockfish',manifest['stockfish']],out/label,0,
                        timeout=min(120,left),slot_fd=slot)
                    attempt.update(status='completed' if result['returncode'] == 0 else 'failed',returncode=result['returncode'])
                    checkpoint()
                    assert result['returncode'] == 0, 'Preserved failed parity process'
                    assert result['peakProcessTreeRssBytes'] < 6*1024**3
                    row = json.loads((out/label/'stdout.txt').read_text().strip().splitlines()[-1])
                    assert row['passed']
                    rows.append(row['fingerprint'])
                assert rows[0] == rows[1] == rows[2], 'Matched controller/search parity failed'
                progress['pairs'].append(dict(seed=seed,matched=True))
                checkpoint(active=None)
            provenance()
            save(out/'gate.json',dict(passed=True,groups=len(progress['pairs']),processes=len(progress['attempts']),
                 protocolSha256=sha(args.plan),strengthGames=0))
            checkpoint(status='complete; fresh safety/strength protocol required',active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required',error=repr(error))
        raise


if __name__ == '__main__': main()
