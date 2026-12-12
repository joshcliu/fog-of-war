"""Fresh Linux mechanism and safety gate; no strength games or promotion."""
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and not plan['strengthGamesAuthorized']
    out = ROOT/plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', attempts=[], groups=[], games=[], strengthGames=0, promotion=False)

    def record(**kwargs):
        progress.update(kwargs, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out/'progress.json', progress)

    record()
    try:
        with compute_slot(plan['id']) as slot:
            for job in plan['afterJobs']:
                completed_absent(job)
            prior = json.loads((ROOT/plan['priorProgress']).read_text())
            assert prior['status'].startswith('complete;') and len(prior['attempts']) == 96
            assert all(a['status'] == 'completed' and a['returncode'] == 0 for a in prior['attempts'])
            assert all(not s['partial'] and s['cleanAudits'] for s in prior['stages'].values())
            assert json.loads((ROOT/plan['localCompletionReview']).read_text())['passed']
            manifest = json.loads((ROOT/plan['manifest']).read_text())
            identity = json.loads((ROOT/plan['frozenParent']).read_text())
            overlay_manifest = None

            def verify():
                verify_files(plan)
                verify_files(manifest)
                verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
                if overlay_manifest is not None:
                    verify_files(overlay_manifest)

            verify()
            save(out/'protocol.json', plan)
            save(out/'hardware.json', hardware_gate())
            deadline = time.monotonic()+plan['wallSeconds']
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')

            def run(label, command, timeout):
                verify()
                left = deadline-time.monotonic()
                assert left > 0, 'Declared total wall budget exhausted'
                entry = dict(id=label, status='running')
                progress['attempts'].append(entry)
                record(status='preflight', active=label)
                folder = out/label
                execution = run_logged([manifest['python'], ROOT/'benchmarks/misty_thp/launch.py',
                    '--mode', 'off', '--', manifest['python'], *command], folder, 0,
                    timeout=min(timeout, left), slot_fd=slot)
                entry.update(status='completed' if execution['returncode']==0 else 'failed', **execution)
                record(active=None)
                assert execution['returncode'] == 0, 'Preserved failed process; no reroll'
                assert execution['peakProcessTreeRssBytes'] < 6*1024**3
                verify()
                return folder

            run('build', [ROOT/'benchmarks/misty_tree_refinement/build.py', '--parent', ROOT/plan['manifest'],
                '--output', ROOT/plan['overlayArtifact']], 120)
            overlay_manifest = json.loads((ROOT/plan['overlayArtifact']/'manifest.json').read_text())
            assert Path(overlay_manifest['source']) == ROOT/plan['overlay']
            verify()
            save(out/'candidate-identity.json', dict(parentManifestSha256=sha(ROOT/plan['manifest']),
                parentIdentitySha256=sha(ROOT/plan['frozenParent']),
                overlayManifestSha256=sha(ROOT/plan['overlayArtifact']/'manifest.json'),
                candidateFiles={**plan['expectedFilesSha256'], **overlay_manifest['expectedFilesSha256']},
                flags=plan['candidateFlags'], defaultChanged=False, strengthEvidence=False))
            probe = [ROOT/'benchmarks/misty_capacity_early/linux_probe.py', '--plan', args.plan.resolve()]

            def diagnostic(label, extra, timeout=60):
                folder = run(label, [*probe, *extra, '--output', out/label], timeout)
                result = json.loads((folder/'result.json').read_text())
                assert result['passed']
                return result

            record(status='waiting for host readiness')
            admission.wait('mechanism')
            diagnostic('structural', ['--mode', 'structural'])
            diagnostic('contracts', ['--mode', 'contracts'])
            for seed in plan['paritySeeds']:
                results = {arm:diagnostic(f'parity-{seed}-{arm}',
                    ['--mode', 'parity', '--seed', seed, '--arm', arm]) for arm in ('parent', 'off')}
                assert results['parent']['fingerprint'] == results['off']['fingerprint']
            for index, case in enumerate(plan['cases']):
                order = ['parent', 'large', 'early', 'both']
                order = order[index % 4:] + order[:index % 4]
                results = {arm:diagnostic(f'case-{index}-{arm}',
                    ['--mode', 'decision', '--index', index, '--arm', arm]) for arm in order}
                assert all(r['before'] == results['parent']['before'] and r['roots'] == results['parent']['roots']
                           for r in results.values())
                progress['groups'].append(dict(case=case['id'], results=results))
                record()
            assert all(g['results'][a]['early'] and g['results'][a]['kingComplete']
                       for g in progress['groups'] for a in ('early', 'both'))
            # This is a new platform, so no requirement to reproduce Mac timing
            # failures. Correct tables and real-clock behavior remain mandatory.
            save(out/'mechanism-gate.json', dict(passed=True, sourcePins=len(plan['expectedFilesSha256']),
                defaultOffPairs=len(plan['paritySeeds']), factorialGroups=len(progress['groups']),
                repairedContexts=sum(not g['results']['large']['kingComplete'] and
                    g['results']['both']['kingComplete'] for g in progress['groups']), strengthEvidence=False))
            for index, spec in enumerate(plan['games']):
                label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
                record(status='waiting for host readiness', pending=label)
                hardware_gate()
                admission.wait(label)
                result = diagnostic(label, ['--mode', 'wire', '--index', index], spec['wallSeconds'])
                progress['games'].append(dict(spec=spec, result=result))
                record(pending=None, admissionSecondsCharged=admission.waited)
            assert len(progress['attempts']) == 31 and len(progress['games']) == 8
            verify()
            save(out/'gate.json', dict(passed=True, processes=31, safetyGames=8,
                protocolSha256=sha(args.plan), identitySha256=sha(out/'candidate-identity.json'),
                strengthEvidence=False, strengthGamesAuthorized=False, promotion=False,
                next='Independent artifact audit, then fresh preregistered strength protocol against early-only parent and strong roster.'))
            record(status='complete; no strength games authorized', active=None)
    except BaseException as error:
        record(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
