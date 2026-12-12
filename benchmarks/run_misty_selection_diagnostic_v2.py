"""One bounded fixed-work diagnostic; never starts safety or strength games."""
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
                for arm in ('off', 'on'):
                    checkpoint(status='fixed-work selection trace', active=f'{index}-{arm}')
                    folder = out / f'case-{index}-{arm}'
                    command = [manifest['python'], ROOT / 'benchmarks/misty_tree_refinement/selection_probe_v2.py',
                        '--manifest', mp, '--case', ROOT / case['path'], '--seed', case['seed'],
                        '--iterations', plan['iterations']]
                    if arm == 'on':
                        command.append('--trace')
                    result = run_logged(command, folder, 0, timeout=120, slot_fd=slot)
                    assert result['returncode'] == 0, 'Diagnostic failure; no retries'
                    lines = (folder / 'stdout.txt').read_text().splitlines()
                    reports[arm] = json.loads(lines[-1])
                assert reports['off']['result'] == reports['on']['result'], 'Instrumentation changed fixed-work result'
                assert reports['off']['beliefDigest'] == reports['on']['beliefDigest']
                trace = reports['on']['trace']
                assert reports['off']['parameters'] == reports['on']['parameters']
                assert reports['on']['parameters']['kluss_k'] == 2
                assert trace['scopeUpdates'] > 0, 'Production scope was not exercised'
                state['pairs'].append(dict(case=case, parity=True,
                    observedLongNullStreak=trace['longestNoneStreak'] >= 256 and trace['noneBelowCapacity'] >= 256,
                    output=reports['on']))
                checkpoint()
            verify_files(plan)
            verify_files(manifest)
            save(out / 'summary.json', dict(valid=True, pairs=len(state['pairs']),
                longNullStreakCases=sum(r['observedLongNullStreak'] for r in state['pairs']),
                strengthEvidence=False, gamesAuthorized=False,
                limitation='Development opening histories only. A null selection streak does not independently prove the knowledge filter caused it or that relaxing scope improves play. No timing comparisons on the shared host.'))
            checkpoint(status='complete; mechanism observation only', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
