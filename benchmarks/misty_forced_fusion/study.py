"""Build isolated forced own-event fusion and execute one fixed, preregistered mechanism study."""
import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_forced_fusion.patch import patch


def read(path):
    return json.loads(Path(path).read_text())


def summarize(results, plan):
    original, off, on = (results[m]['cases'] for m in ('original', 'off', 'on'))
    assert len(original) == len(off) == len(on) == len(plan['privateStreams'])+4
    assert results['off']['contracts']['passed'] and results['on']['contracts']['passed']
    rows = []
    no_overflow_checks = 0
    for a, b, c in zip(original, off, on, strict=True):
        for key in ('stream', 'index', 'capacity', 'completeHistory', 'seed', 'inputSha256'):
            assert a[key] == b[key] == c[key]
        assert len(a['turns']) == len(b['turns']) == len(c['turns'])
        for x, y, z in zip(a['turns'], b['turns'], c['turns'], strict=True):
            assert x['ply'] == y['ply'] == z['ply']
            assert x['recordedClock'] == y['recordedClock'] == z['recordedClock']
            assert x['fingerprint'] == y['fingerprint'] and x['nativeCalls'] == y['nativeCalls']
            if (not x['fingerprint']['stats'][4] and not z['fingerprint']['stats'][4]
                    and x['fingerprint']['stats'][3] and z['fingerprint']['stats'][3]):
                assert x['fingerprint']['rootsSha256'] == z['fingerprint']['rootsSha256']
                no_overflow_checks += 1
        if not a['completeHistory']:
            continue
        def values(case):
            turns = case['turns']
            return dict(empty=sum(t['fingerprint']['stats'][1] == 0 for t in turns),
                finishedEmpty=sum(t['fingerprint']['stats'][1] == 0 and t['fingerprint']['stats'][3]
                                  for t in turns),
                advanceSeconds=sum(t['advanceSeconds'] for t in turns),
                privateBoardsChecked=sum(t['privateBoardsChecked'] for t in turns),
                transitions=turns[-1]['fingerprint']['stats'][6])
        rows.append(dict(stream=a['stream'], original=values(a), candidate=values(c),
            fusionProbes=c['turns'][-1]['fusion'][1],
            fusionAccepted=c['turns'][-1]['fusion'][2], fusionRejected=c['turns'][-1]['fusion'][3]))
    development = rows[0]
    baseline_missing = development['original']['empty']
    required_reduction = math.ceil(plan['minimumRelativeEmptyReduction']*baseline_missing)
    gate = dict(defaultOffParity=True, completeUntruncatedSetParity=True,
        nativeForcedEventContracts=True, noOverflowComparisons=no_overflow_checks,
        developmentActivated=sum(r['fusionAccepted']+r['fusionRejected'] for r in rows)>0,
        developmentReproduced=baseline_missing >= plan['minimumDevelopmentEmpty'],
        developmentImproved=development['candidate']['empty'] <= baseline_missing-required_reduction,
        noHistoryRegressed=all(r['candidate']['empty'] <= r['original']['empty'] for r in rows),
        throughputPassed=sum(r['candidate']['advanceSeconds'] for r in rows) <=
            plan['maximumAggregateAdvanceRatio']*sum(r['original']['advanceSeconds'] for r in rows))
    passed = all(gate[k] for k in ('defaultOffParity', 'completeUntruncatedSetParity', 'developmentActivated',
        'developmentReproduced', 'developmentImproved', 'noHistoryRegressed', 'throughputPassed'))
    return dict(passed=passed, **gate, histories=rows,
        newGames=0, strengthEvidence=False, defaultChanged=False,
        next='Independent source/result review and a separate real-clock controller/safety protocol only if all gates pass. No automatic games; failures remain negative evidence.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    for dependency in plan['prerequisites']:
        assert read(ROOT/dependency)['passed'], dependency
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
        changed = [str(p.relative_to(origin)) for p in origin.rglob('*') if p.is_file()
            and (crate/p.relative_to(origin)).is_file() and sha(p) != sha(crate/p.relative_to(origin))]
        assert changed == ['src/bounded.rs']
        python = Path(job.runtime['pythonPath'])
        job.env['CARGO_TARGET_DIR'] = str(build/'target')
        job.run('toolchain', ['rustc', '--version', '--verbose'], 30)
        job.run('build', [python.parent/'maturin', 'build', '--release', '--locked', '--offline',
            '--interpreter', python, '--out', build/'wheels'], plan['buildSeconds'], cwd=crate)
        wheels = list((build/'wheels').glob('*.whl'))
        assert len(wheels) == 1
        native = build/'native'
        native.mkdir()
        with zipfile.ZipFile(wheels[0]) as wheel:
            assert all((native/n).resolve().is_relative_to(native.resolve()) for n in wheel.namelist())
            wheel.extractall(native)
        assert len(list(native.rglob('*.so'))) == 1
        native_hashes = {str(p.relative_to(ROOT)):sha(p) for p in native.rglob('*') if p.is_file()}
        save(job.out/'native-manifest.json', dict(nativeHashes=native_hashes,
            wheelSha256=sha(wheels[0]), changedFiles=changed,
            sources={str(p.relative_to(ROOT)):sha(p) for p in crate.rglob('*') if p.is_file()},
            defaultChanged=False))
        results = {}
        for mode in ('original', 'off', 'on'):
            for path, digest in native_hashes.items():
                assert sha(ROOT/path) == digest
            folder = job.run(mode, [python, ROOT/'benchmarks/misty_forced_fusion/checks.py',
                '--plan', args.plan.resolve(), '--mode', mode,
                '--output', job.out/mode/'result.json'], plan['processSeconds'])
            results[mode] = read(folder/'result.json')
        for path, digest in native_hashes.items():
            assert sha(ROOT/path) == digest
        gate = summarize(results, plan)
        gate.update(protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']))
        save(job.out/'gate.json', gate)
        job.record(hypothesisPassed=gate['passed'])


if __name__ == '__main__':
    main()
