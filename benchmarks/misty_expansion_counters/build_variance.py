"""Separate expansion uncertainty after the count-only stress gate failed."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_expansion_counters.patch_variance import patch


def read(path):
    return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    finding = read(ROOT/plan['mechanismGate'])
    assert finding['passed'] and finding['mechanismFound']
    prior = read(ROOT/plan['countOnlyGate'])
    assert prior['engineeringPassed'] and not prior['passed']
    with locked_job(args.plan) as job:
        build = ROOT/plan['build']; build.mkdir(parents=True, exist_ok=False)
        source = build/'crate'; source.mkdir()
        origin = ROOT/plan['crate']
        for name in ('Cargo.toml', 'Cargo.lock', 'pyproject.toml'):
            shutil.copyfile(origin/name, source/name)
        shutil.copytree(origin/'src', source/'src')
        lib = source/'src/lib.rs'
        original = lib.read_text()
        lib.write_text(patch(original))
        job.env['CARGO_TARGET_DIR'] = str(build/'target')
        python = Path(job.runtime['pythonPath'])
        job.run('toolchain', ['rustc', '--version', '--verbose'], 30)
        job.run('build', [python.parent/'maturin', 'build', '--release', '--locked',
            '--offline', '--interpreter', python, '--out', build/'wheels'], 600, cwd=source)
        wheels = list((build/'wheels').glob('*.whl')); assert len(wheels) == 1
        runtime = build/'runtime'; runtime.mkdir()
        with zipfile.ZipFile(wheels[0]) as wheel:
            modules = [n for n in wheel.namelist() if n.endswith('.so')]
            assert len(modules) == 1
            native = runtime/Path(modules[0]).name
            native.write_bytes(wheel.read(modules[0]))
        save(job.out/'native-manifest.json', dict(path=str(native), sha256=sha(native),
            wheelSha256=sha(wheels[0]), originalLibSha256=sha(origin/'src/lib.rs'),
            sources={str(p.relative_to(ROOT)):sha(p) for p in source.rglob('*') if p.is_file()},
            defaultChanged=False))
        baseline = ROOT/plan['originalNative']
        results = {}
        for mode in ('original', 'off', 'on'):
            folder = job.run(mode, [python, ROOT/'benchmarks/misty_expansion_counters/checks.py',
                '--native', baseline if mode == 'original' else native,
                '--mode', mode, '--seed', str(plan['seedStart']),
                '--slot-fd', str(job.fd), '--output', job.out/mode/'result.json'],
                plan['processSeconds'])
            results[mode] = read(folder/'result.json')
        assert results['original']['cases'] == results['off']['cases'], 'Default-off changed native behavior'
        assert all(r['casesCount'] == 18 for r in results.values())
        assert results['on']['lifecycle']['passed']
        folder = job.run('counts-control', [python, ROOT/'benchmarks/misty_expansion_counters/checks.py',
            '--native', ROOT/plan['controlNative'], '--mode', 'on', '--seed', str(plan['seedStart']),
            '--slot-fd', str(job.fd), '--output', job.out/'counts-control/result.json'],
            plan['processSeconds'])
        control = read(folder/'result.json')
        folder = job.run('variance-contracts', [python, ROOT/'benchmarks/misty_expansion_counters/variance_checks.py',
            '--native', native, '--seed', str(plan['varianceSeed']), '--slot-fd', str(job.fd),
            '--output', job.out/'variance-contracts/result.json'], plan['processSeconds'])
        arithmetic = read(folder/'result.json'); assert arithmetic['passed']
        comparisons = []
        for parent, candidate in zip(results['off']['cases'], results['on']['cases'], strict=True):
            identity = ('seed', 'side', 'method', 'solveCount')
            assert all(parent[k] == candidate[k] for k in identity)
            comparisons.append(dict(**{k:candidate[k] for k in identity},
                parentDiscovered=parent['discoveredInitiallyUndervaluedBranch'],
                candidateDiscovered=candidate['discoveredInitiallyUndervaluedBranch'],
                parentFinalStrategy=parent['finalStrategy'], candidateFinalStrategy=candidate['finalStrategy']))
        improved = sum(r['candidateDiscovered'] and not r['parentDiscovered'] for r in comparisons)
        regressions = sum(r['parentDiscovered'] and not r['candidateDiscovered'] for r in comparisons)
        control_comparisons = []
        for count, full in zip(control['cases'], results['on']['cases'], strict=True):
            assert all(count[k] == full[k] for k in ('seed','side','method','solveCount'))
            control_comparisons.append(dict(seed=count['seed'], side=count['side'],
                method=count['method'], solveCount=count['solveCount'],
                countsDiscovered=count['discoveredInitiallyUndervaluedBranch'],
                fullDiscovered=full['discoveredInitiallyUndervaluedBranch']))
        over_counts = sum(c['fullDiscovered'] and not c['countsDiscovered'] for c in control_comparisons)
        count_regressions = sum(c['countsDiscovered'] and not c['fullDiscovered'] for c in control_comparisons)
        passed = (all(r['candidateDiscovered'] for r in comparisons) and improved > 0
            and regressions == 0 and over_counts > 0 and count_regressions == 0)
        save(job.out/'gate.json', dict(passed=passed, engineeringPassed=True,
            defaultOffParity=True, lifecycle=results['on']['lifecycle'],
            cases=comparisons, improved=improved, regressions=regressions,
            countsControl=control_comparisons, improvedOverCounts=over_counts,
            regressionsAgainstCounts=count_regressions, varianceArithmetic=arithmetic,
            allStressCasesDiscovered=all(r['candidateDiscovered'] for r in comparisons),
            protocolSha256=sha(args.plan), sourcePins=len(plan['hashes']),
            strengthEvidence=False, newGames=0, linuxValidated=False, defaultChanged=False,
            next='Separate private-history applicability and full-turn safety gates required before any games; a toy pass alone is not playing strength.'))


if __name__ == '__main__':
    main()
