"""Isolated B/AB integration preflight; no games or automatic promotion."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_catastrophe_shortcircuit.release import extract
from benchmarks.misty_tactical_refresh.integration import patch_copy


def read(path):
    return json.loads(Path(path).read_text())


def mechanism(report):
    r = report['refresh'] or {}
    return bool(r.get('committed') and r.get('changedLeaves', 0) > 0
        and r.get('refreshedPolicyPublished') and r.get('resolvedIterations', 0) >= 32)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan)
    assert plan['status'] == 'registered' and not plan['automaticGameLaunch']
    # The prior safety study must be terminal. A failure needs explicit review;
    # this runner cannot silently bypass a clock/infrastructure failure.
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan)
        progress = dict(attempts=[]); pins = {}
        end = time.monotonic()+plan['wallSeconds']
        def record(**kw):
            progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out/'progress.json', progress)
        def verify():
            for name, digest in {**plan['hashes'], **pins}.items():
                assert sha(ROOT/name) == digest, name
        try:
            verify(); save(out/'hardware.json', hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith(('.py', '.rs.inc')):
                    dest = out/'source-snapshot'/name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ROOT/name, dest)
            for field in ('parentManifest', 'primitiveManifest'):
                pins.update(read(ROOT/plan[field])['hashes'])
            review = read(ROOT/plan['primitiveReview'])
            assert review['passed'] and review['compiledSourceOverlayVerified']
            assert read(ROOT/plan['primitiveGate'])['primitiveGatePassed']
            verify()
            pins.update(extract(plan))
            build = ROOT/plan['build']; candidate = build/'candidate'
            shutil.copytree(build/'parent', candidate)
            python_overlay = patch_copy(candidate/'source')
            primitive = ROOT/plan['primitiveBuild']
            # Reuse the exact already-built one-method primitive. Do not rebuild
            # or install a fresh wheel with a different compiler identity.
            shutil.rmtree(candidate/'native')
            shutil.copytree(primitive/'native', candidate/'native')
            shutil.rmtree(candidate/'source/fow_rust')
            shutil.copytree(primitive/'crate', candidate/'source/fow_rust')
            pins.update({str(f.relative_to(ROOT)): sha(f) for f in candidate.rglob('*') if f.is_file()})
            changed_source = [str(f.relative_to(candidate/'source'))
                for f in (candidate/'source').rglob('*') if f.is_file()
                and sha(f) != sha(build/'parent/source'/f.relative_to(candidate/'source'))]
            assert sorted(changed_source) == ['fow_rust/src/lib.rs', 'src/fow_bounded.py', 'src/fow_chess/cfr/gt_cfr.py']
            save(out/'manifest.json', dict(hashes=pins, changedSourceFiles=changed_source,
                pythonOverlay=python_overlay, nativeRebuilt=False, defaultEnabled=False,
                primitiveManifestSha256=sha(ROOT/plan['primitiveManifest'])))
            python = Path(read(ROOT/plan['manifest'])['python'])
            launch = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--', python]
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            def admit(label):
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label)
                assert time.monotonic() < end, 'Study wall limit'
            def probe(stage, index, arm):
                label = f'{stage}-{index}-{arm}'
                verify(); remaining = end-time.monotonic(); assert remaining > 0
                attempt = dict(label=label, status='running'); progress['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                cmd = [*launch, ROOT/'benchmarks/misty_tactical_refresh/probe.py',
                    '--plan', a.plan.resolve(), '--stage', stage, '--index', index, '--arm', arm,
                    '--output', out/label/'result.json']
                try:
                    result = run_logged(cmd, out/label, 0,
                        timeout=min(plan['processSeconds'], remaining), slot_fd=fd)
                    attempt.update(**result, status='completed' if result['returncode'] == 0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed', error=repr(error)); raise
                finally:
                    record(active=None)
                verify()
                assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3, label
                r = read(out/label/'result.json'); assert r['passed']; return r
            admit('real-uci')
            uci = probe('uci', 0, 'off')
            assert uci['oldResponseDrained'] and uci['depth1CacheUnchanged']
            fixed = []
            for i in range(len(plan['fixedCases'])):
                admit(f'fixed-{i}')
                order = ('parent', 'off', 'b', 'a-parent', 'a', 'ab')
                if i % 2: order = tuple(reversed(order))
                group = {arm: probe('fixed', i, arm) for arm in order}
                assert all(x['before'] == group['parent']['before'] for x in group.values())
                roots = group['parent']['fingerprint']['roots']
                assert all(x['fingerprint']['roots'] == roots for x in group.values())
                for old, off in [('parent', 'off'), ('a-parent', 'a')]:
                    for field in ('fingerprint', 'interrupted'):
                        assert group[old][field] == group[off][field], (i, old, field)
                    for field in ('checkpoints', 'stops'):
                        assert group[old]['trace'][field] == group[off]['trace'][field], (i, old, field)
                fixed.append({arm: dict(mechanism=mechanism(group[arm]), refresh=group[arm]['refresh'],
                    move=group[arm]['fingerprint']['move'], iterations=group[arm]['fingerprint']['iterations'])
                    for arm in ('b', 'ab')})
            save(out/'fixed-summary.json', fixed)
            admit('post-commit-interruption')
            interrupted = probe('interrupt', 0, 'b')
            assert interrupted['retainedPolicyVerified'] and interrupted['fingerprint']['iterations'] == 1
            controllers = []
            for i in range(len(plan['controllerCases'])):
                admit(f'controller-{i}')
                order = ('parent', 'a', 'b', 'ab') if i % 2 == 0 else ('ab', 'b', 'a', 'parent')
                group = {arm: probe('controller', i, arm) for arm in order}
                parent = group['parent']
                assert all(x['before'] == parent['before'] for x in group.values())
                assert all(x['fingerprint']['roots'] == parent['fingerprint']['roots'] for x in group.values())
                assert all(x['decision']['budgetSeconds'] == parent['decision']['budgetSeconds'] for x in group.values())
                controllers.append({arm: dict(mechanism=mechanism(r), refresh=r['refresh'],
                    move=r['fingerprint']['move'], seconds=r['decision']['decisionSeconds'],
                    iterations=r['fingerprint']['iterations'], source=r['decision']['source'])
                    for arm, r in group.items()})
            save(out/'controller-summary.json', controllers)
            eligibility = {}
            for arm in ('b', 'ab'):
                f = sum(x[arm]['mechanism'] for x in fixed)
                c = sum(x[arm]['mechanism'] for x in controllers)
                captures = sum(x[arm]['mechanism'] and any(v > 0 for v in
                    x[arm]['refresh'].get('selectedCaptureValues', {}).values()) for x in fixed+controllers)
                eligibility[arm] = dict(fixedCompletedBatches=f, controllerCompletedBatches=c,
                    completedCaptureBatches=captures,
                    passed=f >= plan['gate']['minimumFixedBatches']
                        and c >= plan['gate']['minimumControllerBatches'] and captures >= 1)
            verify(); assert len(progress['attempts']) == 42
            save(out/'gate.json', dict(passed=True, integrityPassed=True, eligibility=eligibility,
                defaultOffParity=True, existingAParity=True, realUciValidated=True,
                interruptedPolicyRetained=True, newGames=0, strengthEvidence=False,
                automaticGameLaunch=False, defaultChanged=False,
                next='Independent terminal audit. Only passing arms may receive a separate ordinary-history safety protocol; no strength admission yet.'))
            record(status='completed; integration diagnostic only', eligibility=eligibility)
        except BaseException as error:
            record(status='failed; preserve evidence', error=repr(error), active=None); raise


if __name__ == '__main__':
    main()
