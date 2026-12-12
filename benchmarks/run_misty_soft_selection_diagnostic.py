"""Bounded causal scope intervention on saved private histories; no games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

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
    state = dict(status='waiting', pairs=[], strengthEvidence=False, gamesAuthorized=False)

    def checkpoint(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', state)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            mp = ROOT / plan['baselineManifest']
            manifest = json.loads(mp.read_text())
            verify_files(manifest)
            assert sha(mp) == plan['baselineManifestSha256']
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'manifest.json', manifest)
            for index, case in enumerate(plan['cases']):
                reports = {}
                arms = ('control', 'default-off', 'soft') if index == 0 else ('control', 'soft')
                for arm in arms:
                    checkpoint(status='scope intervention', active=f'{index}-{arm}')
                    folder = out / f'case-{index}-{arm}'
                    probe = 'selection_probe_v2.py' if arm == 'control' else 'soft_selection_probe.py'
                    command = [manifest['python'], ROOT / 'benchmarks/misty_tree_refinement' / probe,
                        '--manifest', mp, '--case', ROOT / case['path'], '--seed', case['seed'],
                        '--iterations', plan['iterations'], '--trace']
                    if arm == 'soft':
                        command.append('--soft-kluss')
                    result = run_logged(command, folder, 0, timeout=120, slot_fd=slot)
                    assert result['returncode'] == 0, 'Diagnostic failure; no retries'
                    reports[arm] = json.loads((folder / 'stdout.txt').read_text().splitlines()[-1])
                if index == 0:
                    assert reports['control']['result'] == reports['default-off']['result']
                    assert reports['control']['beliefDigest'] == reports['default-off']['beliefDigest']
                    state['defaultOffParity'] = True
                control, soft = reports['control'], reports['soft']
                assert control['parameters'] == soft['parameters']
                assert control['beliefDigest'] == soft['beliefDigest']
                assert control['result']['roots'] == soft['result']['roots']
                assert control['result']['riskCounts'] == soft['result']['riskCounts']
                assert soft['softKluss'] is True and soft['trace']['scopeUpdates'] > 0
                state['pairs'].append(dict(case=case, control=control, soft=soft,
                    rescued=soft['trace']['relaxedSelected'] > 0,
                    moreExpansions=soft['trace']['expansions'] > control['trace']['expansions']))
                checkpoint()
            verify_files(plan)
            verify_files(manifest)
            singleton = [r for r in state['pairs'] if r['control']['beliefWorlds'] == 1]
            passed = len(singleton) == 3 and all(r['rescued'] and r['moreExpansions'] for r in singleton)
            save(out / 'summary.json', dict(valid=True, mechanismPassed=passed,
                defaultOffParity=state['defaultOffParity'], pairs=len(state['pairs']),
                singletonCases=len(singleton), rescuedCases=sum(r['rescued'] for r in state['pairs']),
                strengthEvidence=False, gamesAuthorized=False,
                limitation='Development cases only; restored expansion is not improved tactical accuracy or game strength. Fresh held-out private-history timing/safety validation is required before games.'))
            checkpoint(status='complete; mechanism observation only')
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
