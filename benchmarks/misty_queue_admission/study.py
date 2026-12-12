"""Isolated Linux build, queue equivalence, then a preregistered kernel test."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_queue_admission.patch import patch


def read(path):
    return json.loads(Path(path).read_text())


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan)
    assert plan['status'] == 'registered' and not plan['automaticGameLaunch']
    prior = read(ROOT/plan['requiresClosedReview'])
    assert prior['passed'] and not prior['mechanismGatePassed']
    state = read(ROOT/'results/remote-jobs'/plan['afterJob']/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
        save(out/'protocol.json', plan)
        progress = dict(attempts=[]); pins = {}; end = time.monotonic()+plan['wallSeconds']
        def record(**kw):
            progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out/'progress.json', progress)
        def verify():
            for name, digest in {**plan['hashes'], **pins}.items():
                assert sha(ROOT/name) == digest, name
            for path in (plan['manifest'], plan['candidateManifest']):
                m = read(ROOT/path)
                for name, digest in m.get('hashes', m.get('expectedFilesSha256', {})).items():
                    assert sha(ROOT/name) == digest, name
        try:
            verify(); save(out/'hardware.json', hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest = out/'source-snapshot'/name
                    dest.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT/name, dest)
            admission = HostAdmission(plan['hostAdmission'], plan['resources']['cpuAffinity'], out/'host-admission')
            python = Path(read(ROOT/plan['manifest'])['python'])
            def run(label, command, seconds):
                verify(); record(status='waiting for host readiness', pending=label, active=None)
                admission.wait(label)
                remaining = end-time.monotonic(); assert remaining > 0, 'Study deadline'
                attempt = dict(label=label, status='running'); progress['attempts'].append(attempt)
                record(status='running', active=label, pending=None)
                try:
                    result = run_logged(command, out/label, 0, timeout=min(seconds, remaining), slot_fd=fd)
                    attempt.update(**result, status='completed' if result['returncode'] == 0 else 'failed')
                except BaseException as error:
                    attempt.update(status='failed', error=repr(error)); raise
                finally:
                    record(active=None)
                verify()
                assert result['returncode'] == 0 and result['peakProcessTreeRssBytes'] < 6*1024**3, label
                return out/label
            def probe(label, stage, *extra):
                cmd = [python, ROOT/'benchmarks/misty_thp/launch.py', '--mode', 'off', '--',
                       python, ROOT/'benchmarks/misty_queue_admission/probe.py', '--plan', a.plan.resolve(),
                       '--stage', stage, '--output', out/label, *extra]
                folder = run(label, cmd, plan['processSeconds'])
                result = read(folder/'result.json'); assert result['passed']; return result
            build = ROOT/plan['build']; build.mkdir(parents=True, exist_ok=False)
            origin = ROOT/plan['parentBuild']/'source/fow_rust'; crate = build/'crate'; crate.mkdir()
            for name in ('Cargo.toml', 'Cargo.lock', 'pyproject.toml'):
                shutil.copyfile(origin/name, crate/name)
            shutil.copytree(origin/'src', crate/'src')
            source = crate/'src/bounded.rs'; source.write_text(patch(source.read_text()))
            changed = [str(f.relative_to(crate)) for f in crate.rglob('*') if f.is_file()
                       and sha(f) != sha(origin/f.relative_to(crate))]
            assert changed == ['src/bounded.rs']
            toolchain = ROOT/'.build/misty-5ba2c31-v1'
            env = ['env', f'CARGO_HOME={toolchain}/cargo', f'RUSTUP_HOME={toolchain}/rustup',
                   'CARGO_BUILD_JOBS=2', 'RAYON_NUM_THREADS=4', 'OPENBLAS_NUM_THREADS=1', 'MALLOC_ARENA_MAX=2',
                   f'CARGO_TARGET_DIR={build}/target', f'PATH={toolchain}/cargo/bin:{python.parent}:'+os.environ['PATH']]
            run('build', [*env, python.parent/'maturin', 'build', '--release', '--locked', '--offline',
                '--manifest-path', crate/'Cargo.toml', '--interpreter', python, '--out', build/'wheels'], plan['buildSeconds'])
            wheels = list((build/'wheels').glob('*.whl')); assert len(wheels) == 1
            native = build/'native'; native.mkdir()
            with zipfile.ZipFile(wheels[0]) as wheel:
                assert all((native/n).resolve().is_relative_to(native.resolve()) for n in wheel.namelist())
                wheel.extractall(native)
            assert len(list(native.rglob('*.so'))) == 1
            for directory in (crate, native):
                pins.update({str(f.relative_to(ROOT)):sha(f) for f in directory.rglob('*') if f.is_file()})
            save(out/'native-manifest.json', dict(hashes=pins, wheelSha256=sha(wheels[0]),
                changedFiles=changed, defaultEnabled=False, diagnosticOnly=True))
            probe('contracts', 'contracts')
            reports = {mode:probe('parity-'+mode, 'parity', '--mode', mode) for mode in ('original','off','on')}
            def fingerprints(report):
                return [dict(id=c['id'], capacity=c['capacity'], seed=c['seed'],
                    rows=[r['fingerprint'] for r in c['rows']]) for c in report['cases']]
            assert fingerprints(reports['original']) == fingerprints(reports['off']) == fingerprints(reports['on'])
            for off, on in zip(reports['off']['cases'], reports['on']['cases'], strict=True):
                assert [r['pendingFingerprint'] for r in off['rows']] == [r['pendingFingerprint'] for r in on['rows']]
            skips = sum(c['rows'][-1]['skippedAdmissions'] for c in reports['on']['cases'])
            assert skips > 0, 'No authentic private-history activation; stop before timing'
            save(out/'preflight.json', dict(passed=True, defaultOffParity=True, enabledFixedWorkParity=True,
                privateDecisionsPerArm=sum(len(c['rows']) for c in reports['on']['cases']),
                skippedAdmissions=skips, newGames=0, strengthEvidence=False))
            kernels = {profile:probe('kernel-'+profile, 'kernel', '--profile', profile)
                       for profile in plan['kernel']['profiles']}
            mixed = kernels['mixed']['ratio'] <= plan['kernel']['mixedMaximumRatio']
            unfilled = kernels['unfilled']['optimizedSeconds'] <= (
                kernels['unfilled']['originalSeconds']*plan['kernel']['unfilledMaximumRatio']
                + plan['kernel']['unfilledAbsoluteToleranceSeconds'])
            reject = kernels['reject']['ratio'] < 1.
            verify()
            save(out/'gate.json', dict(passed=True, engineeringGatePassed=mixed and unfilled and reject,
                mixedImprovementPassed=mixed, unfilledNonregressionPassed=unfilled, rejectionControlPassed=reject,
                kernelRatios={k:v['ratio'] for k,v in kernels.items()},
                skippedAdmissions=skips, defaultOff=True, newGames=0, strengthEvidence=False,
                automaticGameLaunch=False, defaultChanged=False,
                next='A pass permits separate authentic-history throughput/full-controller validation only. This synthetic kernel test does not establish stronger play.'))
            record(status='completed; engineering diagnostic only', engineeringGatePassed=mixed and unfilled and reject)
        except BaseException as error:
            record(status='failed; preserve evidence', error=repr(error)); raise


if __name__ == '__main__': main()
