"""One locked, preregistered diagnostic; never starts strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.host_admission import HostAdmission
from benchmarks.misty_belief_rules_audit.locate import completed_absent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and not plan['gamesAuthorized']
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], controllerPairs=[], solverGroups=[], strengthGames=0)

    def checkpoint(**kwargs):
        progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            for job in plan['afterJobs']:
                completed_absent(job)
            prior = json.loads((ROOT/plan['parentProgress']).read_text())
            assert prior['advancementEligible'] and not prior['promotion']
            assert json.loads((ROOT/plan['semanticGate']).read_text())['passed']
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            identities = [json.loads((ROOT/p).read_text()) for p in plan['frozenIdentities']]

            def provenance():
                verify_files(plan)
                verify_files(manifest)
                for identity in identities:
                    verify_files(dict(expectedFilesSha256=identity['candidateFiles']))

            provenance()
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            deadline = time.monotonic()+plan['wallSeconds']
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')

            def run(label, command, timeout):
                provenance()
                left = deadline-time.monotonic()
                assert left > 0, 'Registered wall budget exhausted'
                attempt = dict(label=label, status='running')
                progress['attempts'].append(attempt)
                checkpoint(status='diagnostic', active=label)
                execution = run_logged([manifest['python'],ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode','off','--',manifest['python'],*command],out/label,0,
                    timeout=min(timeout,left),slot_fd=slot)
                attempt.update(status='completed' if execution['returncode']==0 else 'failed',
                               returncode=execution['returncode'])
                checkpoint()
                assert execution['returncode']==0, 'Preserved failed diagnostic process'
                assert execution['peakProcessTreeRssBytes'] < 6*1024**3
                return out/label

            unit = run('entrypoint-checks',[ROOT/'benchmarks/misty_descendant_search/checks.py'],30)
            assert 'Ran 6 tests' in (unit/'stderr.txt').read_text()
            for mode in ('controller','solver'):
                for i,seed in enumerate(plan[mode+'Seeds']):
                    checkpoint(status='waiting for host readiness', active=None)
                    admission.wait(f'{mode}-{seed}')
                    arms = ['parent','off'] if mode=='controller' else ['parent','off','on']
                    if i % 2:
                        arms.reverse()
                    rows = {}
                    for arm in arms:
                        folder = run(f'{mode}-{seed}-{arm}',[
                            ROOT/'benchmarks/misty_descendant_search/probe.py','--mode',mode,
                            '--arm',arm,'--case',ROOT/plan['case'],'--seed',seed,
                            '--stockfish',manifest['stockfish']],90)
                        row = json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1])
                        assert row['passed'] and row['arm']==arm and row['mode']==mode
                        rows[arm] = row
                    assert rows['parent']['before']==rows['off']['before']
                    assert rows['parent']['fingerprint']==rows['off']['fingerprint'], 'Default-off parity failed'
                    if mode == 'controller':
                        progress['controllerPairs'].append(dict(seed=seed,matched=True))
                    else:
                        assert rows['on']['before']==rows['parent']['before'], 'Input/RNG mismatch'
                        assert rows['on']['fingerprint']['roots']==rows['parent']['fingerprint']['roots'], 'Root sample mismatch'
                        baseline = rows['parent']['fingerprint']['observed']
                        candidate = rows['on']['fingerprint']['observed']
                        progress['solverGroups'].append(dict(seed=seed,inputsMatched=True,
                            defaultOffMatched=True,parent=baseline,candidate=candidate,
                            reachedDeeper=candidate['maxExpandedDepth']>=4))
                    checkpoint(active=None)
            assert len(progress['controllerPairs'])==2 and len(progress['solverGroups'])==2
            assert any(g['reachedDeeper'] for g in progress['solverGroups']), 'No deeper expansion in declared matched cases'
            assert len(progress['attempts'])==11
            provenance()
            save(out/'gate.json',dict(passed=True,controllerPairs=2,solverGroups=2,processes=11,
                protocolSha256=sha(args.plan),gamesAuthorized=False,strengthEvidence=False,
                deeperCases=sum(g['reachedDeeper'] for g in progress['solverGroups'])))
            checkpoint(status='complete; independent audit and fresh safety/screen protocol required',active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
