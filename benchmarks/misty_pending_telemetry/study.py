"""Copied-native instrumentation preflight under the existing local compute lock."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_pending_telemetry.patch import patch


def read(path):
    return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    # Do not even wait for compute beside the still-unreviewed strength screen.
    review = read(ROOT/plan['requiresClosedReview'])
    assert review['passed'], 'Existing strength screen must finish and be audited first'
    with locked_job(args.plan) as job:
        build = ROOT/plan['build']
        build.mkdir(parents=True, exist_ok=False)
        origin = ROOT/plan['parentBuild']/'source/fow_rust'
        crate = build/'crate'
        crate.mkdir()
        for name in ('Cargo.toml', 'Cargo.lock', 'pyproject.toml'):
            shutil.copyfile(origin/name, crate/name)
        shutil.copytree(origin/'src', crate/'src')
        file = crate/'src/bounded.rs'
        file.write_text(patch(file.read_text()))
        changed = [str(p.relative_to(origin)) for p in origin.rglob('*')
                   if p.is_file() and 'target' not in p.relative_to(origin).parts
                   and (crate/p.relative_to(origin)).is_file()
                   and sha(p) != sha(crate/p.relative_to(origin))]
        assert changed == ['src/bounded.rs']
        python = Path(job.runtime['pythonPath'])
        job.env['CARGO_TARGET_DIR'] = str(build/'target')
        job.run('toolchain', ['rustc', '--version', '--verbose'], 30)
        job.run('build', [python.parent/'maturin', 'build', '--release', '--locked',
            '--offline', '--interpreter', python, '--out', build/'wheels'],
            plan['buildSeconds'], cwd=crate)
        wheels = list((build/'wheels').glob('*.whl'))
        assert len(wheels) == 1
        native = build/'native'
        native.mkdir()
        with zipfile.ZipFile(wheels[0]) as wheel:
            for name in wheel.namelist():
                assert (native/name).resolve().is_relative_to(native.resolve())
            wheel.extractall(native)
        natives = list(native.rglob('*.so'))
        assert len(natives) == 1
        hashes = {str(p.relative_to(ROOT)):sha(p) for p in native.rglob('*') if p.is_file()}
        save(job.out/'native-manifest.json', dict(nativeHashes=hashes,
            wheelSha256=sha(wheels[0]), changedFiles=changed,
            sources={str(p.relative_to(ROOT)):sha(p) for p in crate.rglob('*') if p.is_file()},
            diagnosticOnly=True, defaultChanged=False))
        results = {}
        for mode in ('original', 'off', 'on'):
            for path, digest in hashes.items():
                assert sha(ROOT/path) == digest
            folder = job.run(mode, [python, ROOT/'benchmarks/misty_pending_telemetry/checks.py',
                '--plan', args.plan.resolve(), '--mode', mode,
                '--output', job.out/mode/'result.json'], plan['processSeconds'])
            results[mode] = read(folder/'result.json')
        for path, digest in hashes.items():
            assert sha(ROOT/path) == digest
        def fingerprints(result):
            return [{k:c[k] for k in ('stream', 'capacity', 'fingerprints')}
                    for c in result['cases']]
        assert fingerprints(results['original']) == fingerprints(results['off']) == fingerprints(results['on'])
        save(job.out/'gate.json', dict(passed=True, fixedWorkParity=True,
            casesPerArm=len(results['on']['cases']), counts=results['on']['counts'],
            syntheticImmediateRejectionAndLaterEviction=True,
            sourcePins=len(plan['hashes']), protocolSha256=sha(args.plan),
            newGames=0, strengthEvidence=False, linuxValidated=False,
            next='Independent closed-artifact review, then separately registered full-cap private-history measurement. No retention repair or strength games admitted by this instrumentation check.'))
        job.record(instrumentationParityPassed=True)


if __name__ == '__main__':
    main()
