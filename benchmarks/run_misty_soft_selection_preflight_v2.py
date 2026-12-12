"""Separate adapter/default-off/deadline/private-clock gates; no strength games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    args = p.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and not plan['gamesAuthorized']
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting', parity=[], deadlines=[], wire=[], private=[],
                 strengthEvidence=False, gamesAuthorized=False)

    def checkpoint(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', state)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            end = time.monotonic() + plan['wallSeconds']
            verify_files(plan)
            mp = ROOT / plan['baselineManifest']
            manifest = json.loads(mp.read_text())
            verify_files(manifest)
            assert sha(mp) == plan['baselineManifestSha256']
            prerequisite = json.loads((ROOT / plan['prerequisiteReview']).read_text())
            assert prerequisite['mechanismPassed'] and prerequisite['defaultOffParity']
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'manifest.json', manifest)

            def run(name, probe, arguments, stdout=True):
                checkpoint(active=name)
                folder = out / name
                remaining = end - time.monotonic()
                assert remaining > 0, 'Whole-study time limit'
                result = run_logged([manifest['python'], ROOT / 'benchmarks/misty_soft_selection' / probe,
                    '--manifest', mp, *arguments], folder, 0,
                    timeout=min(plan['perCaseSeconds'], remaining), slot_fd=slot)
                assert result['returncode'] == 0, 'Failed preflight; preserve and stop'
                if stdout:
                    return json.loads((folder / 'stdout.txt').read_text().splitlines()[-1])

            checkpoint(status='atomic optional-guard contract')
            contract = run('guard-contract', 'guard_probe.py', [])
            assert contract['passed'] and len(contract['checks']) == 5
            state['guardContract'] = contract
            checkpoint(status='default-off parity')
            for i, case in enumerate(plan['fixedCases']):
                rows = {}
                for mode in ('parent', 'off'):
                    rows[mode] = run(f'parity-{i}-{mode}', 'fixed_probe.py',
                        ['--case', ROOT / case, '--mode', mode, '--seed', plan['paritySeed'] + i,
                         '--iterations', 8])
                assert rows['parent']['result'] == rows['off']['result']
                assert rows['parent']['parameters'] == rows['off']['parameters']
                state['parity'].append(dict(case=case, seed=plan['paritySeed'] + i, matched=True))
                checkpoint()
            checkpoint(status='controlled deadline retention')
            for i in range(2):
                r = run(f'deadline-{i}', 'fixed_probe.py', ['--case', ROOT / plan['fixedCases'][-1],
                    '--mode', 'on', '--seed', plan['deadlineSeed'] + i,
                    '--iterations', 4096, '--force-deadline'])
                assert r['softNeighborhood'] and r['interrupted'] and r['trace']['frozen']
                assert r['result']['solution']['iterations'] == r['trace']['forcedAt']
                state['deadlines'].append(r)
                checkpoint()
            checkpoint(status='real protocol smoke')
            for i, mode in enumerate(('parent', 'off', 'on')):
                output = out / f'wire-output-{mode}'
                run(f'wire-{mode}', 'wire_probe.py', ['--mode', mode,
                    '--seed', plan['wireSeed'] + i, '--output', output], stdout=False)
                r = json.loads((output / 'report.json').read_text())
                assert r['passed']
                state['wire'].append(r)
                checkpoint()
            checkpoint(status='held-out private clocks')
            for i, case in enumerate(plan['privateCases']):
                reports = {}
                for enabled in (False, True):
                    arm = 'on' if enabled else 'off'
                    output = out / f'private-output-{i}-{arm}'
                    argv = ['--case', ROOT / case, '--seed', plan['privateSeed'] + i, '--output', output]
                    if enabled:
                        argv.append('--soft-neighborhood')
                    run(f'private-{i}-{arm}', 'private_probe_v2.py', argv, stdout=False)
                    reports[arm] = json.loads((output / 'summary.json').read_text())
                assert reports['on']['decisions'] == reports['off']['decisions']
                assert reports['on']['emergencies'] <= reports['off']['emergencies'], 'Extra emergency decisions'
                state['private'].append(dict(case=case, summaries=reports))
                checkpoint()
            verify_files(plan)
            verify_files(manifest)
            summary = dict(passed=True, guardContract=state['guardContract'], parityPairs=len(state['parity']),
                retainedDeadlineCases=len(state['deadlines']), wireTurns=len(state['wire']),
                pairedPrivateDecisions=sum(r['summaries']['on']['decisions'] for r in state['private']),
                candidateEmergencies=sum(r['summaries']['on']['emergencies'] for r in state['private']),
                controlEmergencies=sum(r['summaries']['off']['emergencies'] for r in state['private']),
                strengthEvidence=False, gamesAuthorized=False)
            save(out / 'gate.json', summary)
            checkpoint(status='complete; separate game protocol required', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
